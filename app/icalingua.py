"""Per-account Icalingua++ workers with session-bound QR and native Windows login."""

import asyncio
import base64
import binascii
import errno
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
from contextlib import suppress
from typing import Literal

from anyio import CancelScope
from fastapi import APIRouter, Depends, Request
from pydantic import Field
from sqlalchemy import select

from . import hosted, onebot
from .auth import admin, session_token
from .core import Problem, digest, error_text, hub, log, require, reveal, seal
from .db import (
    DATA,
    DB,
    ROOT,
    Account,
    IcalinguaBinding,
    NapCatBinding,
    Session,
    User,
    now,
)
from .schemas import QQ, Form, Policy

router = APIRouter(prefix="/api/icalingua", dependencies=[Depends(admin)])
VERSION = "1.26.34"
SDK = "oicq-icalingua-plus-plus"
ACTIONS = onebot.ACTIONS | {"add_friend", "add_group"}
BRIDGE = ROOT / "bridge"
STORAGE = DATA / "icalingua"
workers = {}
scans = {}
EXPIRED = "本次登录已结束，请重新打开 Icalingua++ 登录。"
LOCAL_ONLY = "账号密码仅限在运行财宝的 Windows 电脑上使用。请从启动窗口打开本机后台。"
ISSUES = {
    "mismatch": "扫码账号与填写的 QQ 不一致，请切换手机 QQ 后重试。",
    "expired": "扫码已取消或二维码过期，请重新获取。",
    "dns": "运行财宝的设备无法解析 QQ 登录地址。请检查这台设备的 DNS 和网络。",
    "network": "到 QQ 的连接被拒绝或中断。请检查本机网络和防火墙对随包 Node.js 的出站设置。",
    "network_timeout": "连接 QQ 后未在规定时间内收到响应，请检查网络后再试。",
    "storage": "无法读写登录文件。请检查数据目录权限、路径长度和安全软件的拦截记录。",
    "disk_full": "保存登录文件的磁盘空间不足。请释放空间后重试，保留财宝数据目录。",
    "no_image": "QQ 未返回可用图片。可以选择其他方式登录。",
    "credentials": "QQ 提示账号或密码有误。请核对自己的 QQ 号和密码，财宝不会自动重试。",
    "protected": "QQ 限制了本次登录。请停止尝试，在官方 QQ 内查看账号安全提示。",
    "update": "QQ 要求更新登录组件。请使用受支持的新版组件或官方 QQ。",
    "slider": "QQ 要求滑块验证，当前组件无法在财宝内完成。请在官方 QQ 查看登录提示。",
    "cancelled": "本机密码窗口已取消或超时，未提交密码。",
    "window": "无法打开本机密码窗口。请确认正在 Windows 桌面运行完整解压包。",
    "image_invalid": "收到的二维码图片无法显示。请核对随包组件，或改用 NapCat。",
    "qr_error": "Icalingua++ 未能读取二维码。请先检查登录环境，或改用 NapCat 扫码。",
    "protocol": "Icalingua++ 未通过协议校验。请更新组件或改用 NapCat，不要向陌生服务提供登录资料。",
    "verify": "QQ 要求额外验证，已停止。请在官方 QQ 完成验证，再重新接入。",
    "offline": "QQ 已断开，登录状态未确认。请检查手机 QQ 的设备管理，再重新连接。",
    "version": "Icalingua++ 组件与财宝版本不匹配，请恢复随包组件。",
    "login_error": "QQ 未接受本次登录，请在手机 QQ 核实设备状态，或切换到 NapCat。",
    "runtime": "Icalingua++ 进程未正常运行，请检查 Node.js 和随包组件。",
    "timeout": "等待 QQ 登录超时，请检查网络或使用 NapCat。",
}


NETWORK_ERRORS = {"network", "network_timeout", "dns"}
FIRST_RESPONSE = 20


class LoginIssue(Problem):
    def __init__(self, reason, used_default=False):
        self.reason = reason if isinstance(reason, str) and reason in ISSUES else "runtime"
        self.used_default = used_default
        super().__init__(ISSUES[self.reason])


def storage_issue(error):
    return "disk_full" if error.errno in {errno.ENOSPC, getattr(errno, "EDQUOT", -1)} else "storage"


class Start(Form):
    qq: QQ
    replace: bool = False
    fresh: bool = False
    method: Literal["qr", "password"] = "qr"


class ScanKey(Form):
    scan: str = Field(pattern=r"^[A-Za-z0-9_-]{32}$")


def desktop_port():
    return hosted.desktop.port if os.name == "nt" and hosted.desktop else None


def local_request(req: Request):
    """The native launcher binds IPv4 loopback with proxy headers disabled."""
    port = desktop_port()
    address = f"127.0.0.1:{port}"
    return bool(
        port
        and req.client
        and req.client.host == "127.0.0.1"
        and req.url.scheme == "http"
        and req.headers.get("host") == address
        and (req.method == "GET" or req.headers.get("origin") == f"http://{address}")
        and req.headers.get("sec-fetch-site", "same-origin") == "same-origin"
        and not any(
            key in {"forwarded", "via", "x-real-ip"} or key.startswith("x-forwarded-")
            for key in req.headers
        )
    )


@router.get("/options")
async def options(req: Request):
    return {"local_password": local_request(req)}


def runtime():
    portable = ROOT / "runtime/node.exe"
    exe = str(portable) if os.name == "nt" and portable.is_file() else shutil.which("node")
    if not exe:
        raise Problem("缺少 Node.js 22.12+，请使用 Windows 便携包或最新版 Docker 镜像。")
    if not (BRIDGE / "node_modules" / SDK / "package.json").is_file():
        raise Problem(
            "缺少 Icalingua++ 依赖。请从项目目录运行 npm ci --ignore-scripts --prefix bridge。"
        )
    return exe


def profile_path(identifier):
    if not re.fullmatch("[a-f0-9]{32}", identifier) or STORAGE.is_symlink():
        raise Problem("登录资料目录无效，请核实数据目录。")
    path = STORAGE / identifier
    if path.is_symlink() or path.resolve().parent != STORAGE.resolve():
        raise Problem("登录资料路径无效。")
    return path


async def launch(qq, path, *, direct=False, local_password=False):
    if local_password and (not desktop_port() or direct):
        raise Problem(LOCAL_ONLY)
    exe = runtime()
    try:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError as exc:
        raise LoginIssue(storage_issue(exc)) from None
    # The application master key, DB URL, AI API keys and arbitrary NODE_OPTIONS
    # must never reach a protocol worker.
    env = {
        k: os.environ[k]
        for k in ("SystemRoot", "WINDIR", "TEMP", "TMP", "LANG", "TZ")
        if k in os.environ
    }
    env.update(HOME=str(path), USERPROFILE=str(path), NO_COLOR="1")
    return await asyncio.create_subprocess_exec(
        exe,
        str(BRIDGE / "worker.cjs"),
        qq,
        *(["--default-server"] if direct else []),
        *(["--windows-login", sys.executable] if local_password else []),
        cwd=path,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        limit=12 * 1024 * 1024,
    )


@router.post("/diagnose")
async def diagnose(data: Form):
    """Probe only the pinned SDK's default endpoint, with no account or session."""
    guard = hub.lock("icalingua", "diagnose")
    require(not guard.locked(), "正在检测登录环境，请等待本次检测结束。", 429)
    async with guard:
        result = {"sdk": "runtime", "storage": "unchecked", "network": "unchecked"}
        identifier = secrets.token_hex(16)
        proc = None
        try:
            directory = profile_path(identifier)
            proc = await launch("--diagnose", directory)
            proc.stdin.close()
            async with asyncio.timeout(9):
                line = await proc.stdout.readline()
            # Let a normal child flush and exit before any forced cleanup.
            # A stuck system DNS resolver can outlive the socket deadline.
            with suppress(TimeoutError):
                await asyncio.wait_for(proc.wait(), 1)
            if len(line) > 512 or not line.endswith(b"\n"):
                return result
            report = json.loads(line)
            if not isinstance(report, dict) or report.get("kind") != "diagnostic":
                return result
            for key, choices in (
                ("sdk", ("ok", "version")),
                ("storage", ("ok", "storage", "disk_full")),
                ("network", ("ok", *NETWORK_ERRORS)),
            ):
                if report.get(key) in choices:
                    result[key] = report[key]
        except LoginIssue as exc:
            if exc.reason in {"storage", "disk_full"}:
                result.update(storage=exc.reason, sdk="unchecked")
        except (Problem, OSError, ValueError, TimeoutError):
            pass
        finally:
            if proc is not None and proc.returncode is None:
                with suppress(ProcessLookupError):
                    proc.kill()
                await proc.wait()
            remove_profile(identifier)
        return result


class LocalPeer(onebot.Peer):
    protocol = "icalingua"
    actions = ACTIONS

    def failure(self, action, response):
        code = response.get("retcode")
        reason = response.get("code")
        if code == 102 and type(reason) is int:
            return Problem(f"QQ 拒绝本次操作（返回码 {reason}），请核实权限或验证要求")
        if code == 409:
            return Problem("QQ 本地名单中已存在此好友或群，请先同步名单。")
        if code in (400, 404, 104):
            return Problem("Icalingua++ 未执行操作，请核实号码、在线状态和版本")
        return onebot.ReplyLost("未收到确定的 Icalingua++ 回执，结果待核实")

    async def close(self):
        await self.ws.stop()


class Worker:
    def __init__(self, qq, owner, actor, a, binding, fresh=False, *, local_password=False):
        self.qq, self.owner, self.actor = qq, owner, actor
        self.existing = (a.id, digest(a.token), a.enabled) if a else None
        self.old = binding.profile if binding else ""
        self.local_password = local_password
        self.last_seen = now()
        # An explicit password login must not silently use a saved token.
        self.profile = (
            self.old if self.old and not (fresh or local_password) else secrets.token_hex(16)
        )
        self.directory = profile_path(self.profile)
        self.token = secrets.token_urlsafe(24)
        self.expires = now() + (300 if local_password else 180)
        self.phase = "prompt" if local_password else "preparing"
        self.image = self.error = self.reason = ""
        self.direct = False
        self.peer = self.proc = self.task = None
        self.closing = False

    def snapshot(self):
        data = {
            "phase": self.phase,
            "qq": self.qq,
            "error": self.error,
            "reason": self.reason,
            "route": "default" if self.direct else "auto",
            "windows_setup": bool(hosted.desktop and hosted.desktop.setup),
            "server_scan": bool(not hosted.desktop and hosted.endpoints()),
        }
        if self.phase in {"qr", "device"}:
            data.update(image=self.image, remaining=max(0, self.expires - now()))
        if self.phase == "connected":
            data.update(account=self.peer.aid)
        return data

    def owner_valid(self, db):
        if not self.owner:
            return True
        if self.local_password and not self.peer and now() - self.last_seen > 30:
            return False
        return (
            self.expires > now()
            and db.scalar(
                select(User.id)
                .join(Session)
                .where(
                    Session.token == self.owner,
                    Session.expires > now(),
                    User.active.is_(True),
                    User.role == "admin",
                )
            )
            is not None
        )

    async def send_json(self, packet):
        if self.closing or not self.proc or self.proc.returncode is not None:
            raise onebot.ReplyLost("Icalingua++ 已断开，结果待核实")
        raw = json.dumps({"kind": "call", **packet}, ensure_ascii=False, separators=(",", ":"))
        self.proc.stdin.write(raw.encode() + b"\n")
        await self.proc.stdin.drain()

    async def activate(self, packet):
        if packet.get("qq") != self.qq:
            raise Problem(ISSUES["mismatch"])
        if (packet.get("app"), packet.get("version"), packet.get("protocol")) != (
            SDK,
            VERSION,
            "v11",
        ):
            raise Problem(ISSUES["version"])
        async with hub.lock("pair", self.qq):
            with DB.begin() as db:
                if not self.owner_valid(db) or self.closing or workers.get(self.qq) is not self:
                    raise Problem(EXPIRED)
                a = db.scalar(select(Account).filter_by(qq=self.qq))
                before = (a.id, digest(a.token), a.enabled) if a else None
                if before != self.existing or (a and (a.id in onebot.links or a.online)):
                    raise Problem("当前账号接入状态有变化，请重新确认。")
                if not a:
                    a = Account(
                        qq=self.qq,
                        policy=Policy().model_dump(),
                        token=seal(secrets.token_urlsafe(32)),
                    )
                    db.add(a)
                    db.flush()
                previous = db.get(IcalinguaBinding, a.id)
                if (previous.profile if previous else "") != self.old:
                    raise Problem("账号的登录资料已更新，请重新核对。")
                if previous:
                    previous.profile = self.profile
                else:
                    # A successful, explicitly confirmed switch invalidates the old WS token.
                    old = db.get(NapCatBinding, a.id)
                    binding = IcalinguaBinding(account=a.id, profile=self.profile)
                    if old:
                        if old.configured:
                            binding.former_endpoint = old.endpoint
                            binding.former_digest = digest(reveal(a.token))
                        db.delete(old)
                    a.token, a.login_url = seal(secrets.token_urlsafe(32)), ""
                    db.add(binding)
                a.enabled, a.online, a.seen = True, True, now()
                a.nickname = str(packet.get("nickname") or self.qq)[:100]
                a.version = "Icalingua++ " + VERSION
            self.peer = LocalPeer(self, a)
            self.peer.ready = True
            onebot.links[a.id] = self.peer
            self.phase, self.image = "connected", ""
            self.expires = now() + 60
            hub.push("accounts", a.id)
            log("connection", "Icalingua++ 个人 QQ 已核验并连接", a.id, actor=self.actor)
            if self.old and self.old != self.profile:
                remove_profile(self.old)

    def receive(self, packet):
        peer = self.peer
        if packet.get("kind") == "reply":
            future = peer.pending.get(str(packet.get("echo")))
            if future and not future.done():
                future.set_result(packet)
        elif packet.get("kind") == "event":
            event = packet.get("event")
            if not isinstance(event, dict) or str(event.get("self_id")) != self.qq:
                raise Problem(ISSUES["mismatch"])
            if peer.events.full():
                raise Problem("消息队列已满，连接已暂停。")
            peer.events.put_nowait(event)
        else:
            raise Problem(ISSUES["runtime"])

    async def online(self):
        # Keep the reader independent. Incoming workflows and sync issue RPCs on this very pipe.
        for kind in ("user", "group"):
            try:
                await onebot.sync(self.peer.aid, kind)
            except Exception as ex:
                if not self.closing:
                    log("sync", "首次同步未完成 · " + error_text(ex), self.peer.aid, "warning")
        while True:
            await asyncio.sleep(40)
            state = await self.peer.rpc("get_status")
            if not onebot.online_status(state):
                raise Problem(ISSUES["offline"])
            self.peer.mark(True)

    async def read(self):
        raw = await self.proc.stdout.readline()
        if not raw:
            raise Problem(ISSUES["runtime"])
        packet = json.loads(raw)
        if not isinstance(packet, dict):
            raise Problem(ISSUES["runtime"])
        if packet.get("kind") == "error":
            raise LoginIssue(packet.get("reason"), packet.get("usedDefault") is True)
        return packet

    async def continue_device(self):
        require(
            self.local_password and self.phase == "device" and not self.closing,
            "未等待设备验证，或已继续登录。",
            409,
        )
        self.phase, self.image = "authenticating", ""
        self.expires = now() + 35
        try:
            self.proc.stdin.write(b'{"kind":"continue_device"}\n')
            await self.proc.stdin.drain()
        except (OSError, RuntimeError):
            await self.stop()
            raise Problem(ISSUES["offline"]) from None

    async def login(self):
        while True:
            if self.phase in {"preparing", "authenticating"} and self.owner:
                try:
                    async with asyncio.timeout(30 if self.local_password else FIRST_RESPONSE):
                        packet = await self.read()
                except TimeoutError:
                    raise LoginIssue("network_timeout") from None
            else:
                packet = await self.read()
            kind = packet.get("kind")
            if self.local_password and self.phase == "prompt" and kind == "authenticating":
                self.phase = "authenticating"
                continue
            if self.local_password and self.phase != "authenticating":
                raise LoginIssue("verify")
            if kind == "online":
                await self.activate(packet)
                return
            if kind != ("device" if self.local_password else "qr"):
                raise Problem(ISSUES["runtime"])
            if not self.owner:
                raise Problem("登录状态已过期，请在账号管理重新扫码。")
            png = packet.get("png")
            try:
                valid = (
                    isinstance(png, str)
                    and len(png) <= 350_000
                    and base64.b64decode(png, validate=True).startswith(b"\x89PNG\r\n\x1a\n")
                )
            except (ValueError, binascii.Error):
                valid = False
            if not valid:
                raise LoginIssue("image_invalid")
            self.image, self.phase = "data:image/png;base64," + png, kind
            self.expires = min(self.expires, now() + 120)

    async def connect(self):
        if self.local_password:
            self.proc = await launch(self.qq, self.directory, local_password=True)
            await self.login()
            return
        self.proc = await launch(self.qq, self.directory)
        try:
            await self.login()
        except LoginIssue as exc:
            # Only retry a fresh manual login before *any* QR. Never replay
            # an accepted scan, a verification, an account resume or an RPC.
            if (
                not self.owner
                or self.profile == self.old
                or self.phase != "preparing"
                or exc.reason not in NETWORK_ERRORS
                or exc.used_default
            ):
                raise
            await self.finish()
            self.proc = None
            with DB() as db:
                if self.closing or workers.get(self.qq) is not self or not self.owner_valid(db):
                    raise Problem(EXPIRED) from None
            self.direct = True
            self.proc = await launch(self.qq, self.directory, direct=True)
            await self.login()

    async def pump(self):
        while True:
            self.receive(await self.read())

    async def run(self):
        tasks = []
        try:
            async with asyncio.timeout(295 if self.local_password else (175 if self.owner else 60)):
                await self.connect()
            tasks = [asyncio.create_task(f()) for f in (self.pump, self.online, self.peer.consume)]
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        except asyncio.CancelledError:
            raise
        except Exception as ex:
            self.error = (
                ISSUES["timeout"]
                if isinstance(ex, TimeoutError)
                else (str(ex) if isinstance(ex, Problem) else ISSUES["runtime"])
            )
            self.reason = (
                ex.reason
                if isinstance(ex, LoginIssue)
                else next((code for code, text in ISSUES.items() if text == self.error), "")
            )
            self.phase = "failed"
            self.expires = now() + 60
            if not self.closing:
                log(
                    "connection",
                    self.error,
                    self.peer.aid if self.peer else (self.existing[0] if self.existing else None),
                    "warning",
                    self.actor,
                    # The active QR dialog already presents a manual failure.
                    # Keep warnings in the audit trail and notify live disconnects.
                    notify=bool(self.peer or not self.owner),
                )
        finally:
            self.closing = True
            self.image = ""
            if self.peer:
                self.peer.detach()
            with CancelScope(shield=True):
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                await self.finish()
                if workers.get(self.qq) is self:
                    workers.pop(self.qq, None)
                if self.profile != self.old and not self.peer:
                    remove_profile(self.profile)

    async def finish(self):
        if not self.proc:
            return
        if self.proc.returncode is None:
            with suppress(OSError, RuntimeError):
                self.proc.stdin.write(b'{"kind":"stop"}\n')
                self.proc.stdin.close()
            try:
                await asyncio.wait_for(self.proc.wait(), 2)
            except TimeoutError:
                with suppress(ProcessLookupError):
                    self.proc.kill()
                await self.proc.wait()
        with suppress(OSError):
            (self.directory / "state" / self.qq / "qrcode.png").unlink(missing_ok=True)

    async def stop(self):
        # A second stop must not cancel an in-progress subprocess cleanup.
        scans.pop(self.token, None)
        self.image = ""
        if not self.closing:
            self.closing = True
            if self.task is not None:
                self.task.cancel()
        if self.task is not None:
            await asyncio.gather(self.task, return_exceptions=True)
        if workers.get(self.qq) is self:
            workers.pop(self.qq, None)


def remove_profile(identifier):
    """Only internally generated profile names are ever removable."""
    with suppress(Problem, OSError):
        shutil.rmtree(profile_path(identifier))


def start(worker):
    workers[worker.qq] = worker
    worker.task = hub.spawn(worker.run())


async def shutdown():
    scans.clear()
    await asyncio.gather(*(w.stop() for w in list(workers.values())))


def resume():
    with DB() as db:
        for a, binding in db.execute(
            select(Account, IcalinguaBinding)
            .join(IcalinguaBinding)
            .where(Account.enabled.is_(True))
        ):
            if a.qq not in workers:
                try:
                    start(Worker(a.qq, "", "系统", a, binding))
                except Problem as e:
                    log("connection", str(e), a.id, "warning")


async def expire():
    for token, worker in list(scans.items()):
        with DB() as db:
            expired = worker.expires <= now() or not worker.owner_valid(db)
        if expired:
            scans.pop(token, None)
            if not worker.peer and not worker.closing:
                await worker.stop()


def checked(token, req):
    w = scans.get(token)
    require(w and w.owner == digest(session_token(req)) and w.expires > now(), EXPIRED, 410)
    if w.local_password:
        require(local_request(req), LOCAL_ONLY, 403)
        require(w.peer or now() - w.last_seen <= 30, EXPIRED, 410)
        w.last_seen = now()
    return w


@router.post("/start")
async def begin(data: Start, req: Request, user=Depends(admin)):
    local_password = data.method == "password"
    if local_password:
        require(local_request(req), LOCAL_ONLY, 403)
    require(10000 <= int(data.qq) <= 0xFFFFFFFF, "Icalingua++ 要求有效的个人 QQ 号。", 422)
    runtime()
    await expire()
    owner = digest(session_token(req))
    async with hub.lock("pair", data.qq):
        current = workers.get(data.qq)
        if current and current.closing and current.owner == owner and not current.peer:
            await current.stop()
            current = workers.get(data.qq)
        if (
            current
            and current.owner == owner
            and current.token in scans
            and not current.peer
            and not current.closing
            and not data.fresh
            and not local_password
            and not current.local_password
        ):
            return {
                "scan": current.token,
                "local_password": local_request(req),
                **current.snapshot(),
            }
        require(not current, "这个 QQ 正在连接或已登录，请先结束原连接。", 409)
        if local_password:
            require(
                not any(w.local_password and not w.peer for w in workers.values()),
                "请先结束另一个本机密码登录。",
                409,
            )
        require(
            sum(not w.peer for w in workers.values()) < 8, "有多个登录正在进行，请稍后重试。", 429
        )
        with DB() as db:
            a = db.scalar(select(Account).filter_by(qq=data.qq))
            binding = db.get(IcalinguaBinding, a.id) if a else None
            if a:
                require(
                    not a.online and a.id not in onebot.links,
                    "此 QQ 仍然在线。请先关闭原协议端的连接。",
                    409,
                )
                require(a.enabled or data.replace or binding, "此 QQ 已停止接入，请先启用。", 409)
                require(binding or data.replace, "请先确认从 NapCat 切换到 Icalingua++。", 409)
            worker = Worker(
                data.qq, owner, user.name, a, binding, data.fresh, local_password=local_password
            )
        start(worker)
        scans[worker.token] = worker
        return {"scan": worker.token, "local_password": local_request(req), **worker.snapshot()}


@router.get("/status")
async def status(scan: str, req: Request):
    return checked(scan, req).snapshot()


@router.post("/continue-device")
async def continue_device(data: ScanKey, req: Request):
    worker = checked(data.scan, req)
    await worker.continue_device()
    return {"ok": True}


@router.post("/cancel")
async def cancel(data: ScanKey, req: Request):
    worker = checked(data.scan, req)
    scans.pop(data.scan, None)
    # Closing a successful login dialog must not disconnect the account.
    if not worker.peer:
        await worker.stop()
    return {"ok": True}


async def control(aid, action):
    with DB() as db:
        a = db.get(Account, aid)
        binding = db.get(IcalinguaBinding, aid)
        if not binding:
            return False
    async with hub.lock("pair", a.qq):
        w = workers.get(a.qq)
        if w and action != "start":
            await w.stop()
        if action != "stop" and a.qq not in workers:
            with DB() as db:
                a = db.get(Account, aid)
                binding = db.get(IcalinguaBinding, aid)
                if binding and a.enabled and aid not in onebot.links:
                    start(Worker(a.qq, "", "系统", a, binding))
    return True
