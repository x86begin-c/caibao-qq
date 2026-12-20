"""Administrator-owned QR sessions. QQ credentials stay with the local QQ client."""

import asyncio
import hmac
import os
import secrets
from contextlib import suppress
from dataclasses import dataclass
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from sqlalchemy import select

from . import hosted, icalingua, onebot
from .auth import admin, session_token
from .core import Problem, digest, hub, identity, log, one, require, reveal, seal
from .db import DB, Account, IcalinguaBinding, NapCatAccess, NapCatBinding, Session, now
from .napcat_client import UNAVAILABLE, WebUI, parse_access, reverse_base, sources
from .schemas import QQ, Form, Policy

router = APIRouter(prefix="/api/napcat", dependencies=[Depends(admin)])
TIMEOUT = 300
EXPIRED = "本次扫码已结束，请重新打开扫码登录。"
CHANGED = "QQ 登录账号发生变化，已停止接入。请核对手机 QQ 上的账号后重试。"
CONFLICT = "此连接与 NapCat 中的已有配置冲突，未覆盖。请先在 NapCat 检查财宝连接。"


class Instance(Form):
    source: str = Field(pattern=r"^[0-9a-f]{64}$")


class Start(Instance):
    access: str = Field(default="", max_length=2048)
    remember: bool = False
    code: str = Field(default="", pattern=r"^(?:[0-9]{6})?$")
    account: int | None = Field(default=None, gt=0)
    expected_qq: QQ | None = None


class Ticket(Form):
    scan: str = Field(pattern=r"^[A-Za-z0-9_-]{32}$")


class Bind(Ticket):
    qq: QQ
    migrate: bool = False


class Retention(Ticket):
    enabled: bool


@dataclass
class Scan:
    owner: str
    client: WebUI
    expires: int
    expected: str
    seen: str = ""
    issued_qr: bool = False
    migration: tuple[int, str] | None = None
    bound: int | None = None
    timer: asyncio.TimerHandle | None = None
    recovery_requested: bool = False

    @property
    def key(self):
        return digest(self.client.base)

    @property
    def hosted(self):
        return self.client.base in hosted.endpoints()


scans: dict[str, Scan] = {}
last_logout: dict[str, float] = {}


async def wait_for_new_credential(base):
    # NapCat 4.18 signs identical credentials within one second. Logout of a
    # scan or previous check would otherwise also revoke a rapid next login.
    delay = last_logout.get(base, 0) + 1.05 - asyncio.get_running_loop().time()
    if delay > 0:
        await asyncio.sleep(delay)


async def revoke(client):
    # This endpoint revokes only the short-lived WebUI credential, never the QQ login.
    last_logout[client.base] = asyncio.get_running_loop().time()
    with suppress(Problem, HTTPException, TimeoutError):
        async with asyncio.timeout(2):
            await client.request("auth/logout")


def schedule_revoke(client):
    # The same request can replace a scan before the background logout has even started.
    last_logout[client.base] = asyncio.get_running_loop().time()
    hub.spawn(revoke(client))


def release(scan):
    flow = scans.pop(scan, None)
    if flow:
        if flow.timer:
            flow.timer.cancel()
        schedule_revoke(flow.client)


async def shutdown():
    active = list(scans.values())
    scans.clear()
    for flow in active:
        if flow.timer:
            flow.timer.cancel()
    await asyncio.gather(*(revoke(f.client) for f in active))


def owner(req):
    return digest(session_token(req))


def check_flow(scan, req):
    flow = scans.get(scan)
    require(flow and flow.owner == owner(req) and flow.expires > now(), EXPIRED, 410)
    return flow


def resolve(key):
    urls = sources()
    for index, url in enumerate(urls):
        if digest(url) == key:
            if url in hosted.endpoints():
                return url, hosted.access(index + 1)
            return url, os.getenv("NAPCAT_WEBUI_TOKEN", "") if not index else ""
    raise Problem("登录实例已变更，请重新打开扫码登录。")


def offline_owner(key):
    with DB() as db:
        rows = db.execute(
            select(Account.id, Account.qq)
            .join(NapCatBinding)
            .filter(
                NapCatBinding.endpoint == key,
                NapCatBinding.configured,
                Account.enabled,
                ~Account.online,
            )
        ).all()
        if len(rows) == 1:
            aid, qq = rows[0]
            if aid not in onebot.links and not db.get(IcalinguaBinding, aid):
                return qq
    return None


async def waiting_for_code(client):
    state = await client.state()
    return (
        state.get("isLogin") is False
        and state.get("loginPhase") == "waiting_qrcode"
        and not any(
            state.get(k)
            for k in ("coreReady", "qrLoginAccepted", "isOffline", "qrcodeurl", "loginError")
        )
        and (await client.scan())["phase"] == "preparing"
    )


async def restore_slot(key, link):
    """Defer to normal startup and any interactive scan. Never choose a different account."""
    await asyncio.sleep(12)
    async with hub.lock("webui", key):
        if any(f.key == key for f in scans.values()) or not (qq := offline_owner(key)):
            return
        base, access = resolve(key)
        if base not in hosted.endpoints() or hosted.desktop:
            return
        client = WebUI(base)
        try:
            await wait_for_new_credential(base)
            if not await client.authorize(parse_access(access, base), ""):
                return
            if (
                await client.request("QQLogin/GetQuickLoginQQ") == qq
                and await client.request("QQLogin/GetQuickLoginList") == []
                and await waiting_for_code(client)
                and offline_owner(key) == qq
            ):
                await link.rpc(dict(action="restore", id=secrets.token_hex(16), qq=qq))
        except (Problem, HTTPException, TimeoutError):
            pass  # Interactive login remains available. Do not retry a login automatically.
        finally:
            if client.credential:
                await revoke(client)


@router.get("/instances")
async def instances(account: int | None = None):
    with DB() as db:
        preferred = None
        if account:
            one(db, Account, account)
            binding = db.get(NapCatBinding, account)
            preferred = binding.endpoint if binding else None
        items = []
        for i, url in enumerate(sources()):
            key = digest(url)
            if url in hosted.endpoints():
                bound = db.scalar(
                    select(Account.qq).join(NapCatBinding).filter(NapCatBinding.endpoint == key)
                )
                setup = hosted.desktop.setup if hosted.desktop else None
                items.append(
                    {
                        "id": key,
                        "server": True,
                        "address": f"Windows 本机 {i + 1}"
                        if hosted.desktop
                        else f"服务器账号 {i + 1}",
                        "windows": bool(hosted.desktop),
                        "component": hosted.desktop.component if hosted.desktop else "",
                        "needs_install": bool(hosted.desktop and hosted.desktop.needs_install),
                        "setup_state": setup.setup_state if setup else "",
                        "setup_progress": setup.setup_progress if setup else None,
                        "setup_download": getattr(setup, "setup_download", None),
                        "issue": hosted.desktop.issue(i + 1) if hosted.desktop else "",
                        "managed": True,
                        "saved": False,
                        "preferred": key == preferred,
                        "bound_qq": bound or "",
                    }
                )
                continue
            managed = not i and bool(os.getenv("NAPCAT_WEBUI_TOKEN"))
            items.append(
                {
                    "id": key,
                    "address": urlsplit(url).netloc,
                    "managed": managed,
                    "saved": bool(db.get(NapCatAccess, key)),
                    "preferred": key == preferred,
                }
            )
    return items


@router.post("/windows-setup")
async def windows_setup(data: Form, req: Request, user=Depends(admin)):
    # Only a local, authenticated request may bring up the native launcher.
    # It accepts no file, URL, credentials, edition or command from the web UI.
    desktop = hosted.desktop
    require(desktop and desktop.setup and desktop.needs_install, "当前无需准备本机组件。", 409)
    require(
        req.client
        and req.client.host == "127.0.0.1"
        and req.url.hostname in {"localhost", "127.0.0.1"},
        "请在运行财宝的 Windows 电脑上打开本机管理页并确认组件来源。",
        403,
    )
    setup = desktop.setup
    if setup.setup_state not in {"preparing", "confirming", "installing"}:
        setup.request_setup()
        log("connection", "管理员请求在 Windows 本机准备个人 QQ 组件", actor=user.name)
    return {"state": setup.setup_state}


@router.post("/forget")
async def forget(data: Instance, req: Request):
    base, _ = resolve(data.source)
    require(base not in hosted.endpoints(), "配对由本机启动程序维护。")
    async with hub.lock("webui", data.source):
        with DB.begin() as db:
            saved = db.get(NapCatAccess, data.source)
            if saved:
                db.delete(saved)
        for scan, flow in list(scans.items()):
            if flow.key == data.source:
                release(scan)
    return {"ok": True}


@router.post("/start")
async def start(data: Start, req: Request):
    base, env_token = resolve(data.source)
    if hosted.desktop:
        require(not hosted.desktop.needs_install, "请先在本机确认并准备个人 QQ 组件。", 409)
        issue = hosted.desktop.issue(hosted.endpoints().index(base) + 1)
        require(not issue, issue, 409)
    async with hub.lock("webui", data.source):
        for scan, flow in list(scans.items()):
            if flow.key != data.source:
                continue
            with DB() as db:
                valid = db.scalar(
                    select(Session.id).where(Session.token == flow.owner, Session.expires > now())
                )
            require(
                flow.owner == owner(req) or flow.expires <= now() or not valid,
                "另一位管理员正在连接此实例，请稍后重试。",
                409,
            )
            release(scan)
        expected = data.expected_qq or ""
        with DB() as db:
            if data.account:
                a = one(db, Account, data.account)
                require(a.enabled or db.get(IcalinguaBinding, a.id), "请先在账号卡片上启用接入")
                require(not expected or expected == a.qq, "请核对要连接的 QQ 号。", 409)
                expected = a.qq
            if base in hosted.endpoints():
                bound = db.scalar(
                    select(Account.qq)
                    .join(NapCatBinding)
                    .filter(NapCatBinding.endpoint == data.source)
                )
                require(
                    not bound or not expected or bound == expected,
                    "此位置已绑定其他 QQ，请选择对应位置。",
                    409,
                )
                expected = expected or bound or ""
            saved = db.get(NapCatAccess, data.source)
            if env_token:
                require(not data.access, "此实例由部署端配置，请在部署端更新管理密钥")
                access = parse_access(env_token, base)
            elif data.access:
                access = parse_access(data.access, base)
            else:
                require(saved, "首次连接需要粘贴 NapCat 启动窗口中的管理链接。")
                access = reveal(saved.secret)
        try:
            hosted.request_start(base)
        except (OSError, RuntimeError):
            raise Problem("服务器 QQ 启动请求失败，请检查此位置的配对卷。") from None
        await wait_for_new_credential(base)
        client = WebUI(base)
        try:
            if not await client.authorize(access, data.code):
                return {"phase": "otp"}
        except Problem as exc:
            if base in hosted.endpoints() and str(exc) == UNAVAILABLE and not data.code:
                return {"phase": "booting"}
            raise
        try:
            version = await client.version()
            require(identity(session_token(req)), "请重新登录", 401)
            if data.remember and data.access:
                with DB.begin() as db:
                    db.merge(NapCatAccess(endpoint=data.source, secret=seal(access)))
            scan = secrets.token_urlsafe(24)
            flow = Scan(owner(req), client, now() + TIMEOUT, expected)
            scans[scan] = flow
            flow.timer = asyncio.get_running_loop().call_later(TIMEOUT, release, scan)
            return {"phase": "preparing", "scan": scan, "version": version, "ttl": TIMEOUT}
        except BaseException:
            schedule_revoke(client)
            raise


def connection_status(flow):
    aid = flow.bound
    with DB() as db:
        a = one(db, Account, aid)
        b = one(db, NapCatBinding, aid)
        require(a.enabled, "该账号已停止接入，请先启用。")
        require(a.qq == flow.seen and b.endpoint == flow.key and b.configured, CHANGED)
        peer = onebot.links.get(aid)
        ready = bool(peer and peer.ready and peer.qq == a.qq and a.online)
        return {
            "phase": "connected" if ready else "connecting",
            "account": a.id,
            "qq": a.qq,
            "nickname": a.nickname,
            "qq_version": b.qq_version,
        }


async def poll(scan, req, refresh=False):
    flow = check_flow(scan, req)
    async with hub.lock("webui", flow.key):
        check_flow(scan, req)
        if flow.bound is not None:
            return connection_status(flow)
        data = await flow.client.scan(refresh)
        check_flow(scan, req)
        if (
            data["phase"] == "preparing"
            and flow.hosted
            and not hosted.desktop
            and not flow.recovery_requested
            and not flow.issued_qr
            and now() >= flow.expires - TIMEOUT + 12
        ):
            from .napcat_friends import channels

            link = channels.get(flow.key)
            if link and await waiting_for_code(flow.client):
                check_flow(scan, req)
                flow.recovery_requested = True
                await link.rpc(dict(action="refresh", id=secrets.token_hex(16)))
                check_flow(scan, req)
        if data["phase"] == "qr":
            flow.issued_qr = True
        elif data["phase"] in ("expired", "offline"):
            flow.issued_qr = False
        if data["phase"] == "confirm":
            qq = data["qq"]
            require(
                not flow.expected or flow.expected == qq,
                "登录的 QQ 与所选账号不一致，请切换实例。",
                409,
            )
            require(not flow.seen or flow.seen == qq, CHANGED, 409)
            flow.seen = qq
            with DB() as db:
                existing = db.scalar(select(Account).filter_by(qq=qq))
                data["existing"] = bool(existing)
                local = existing and db.get(IcalinguaBinding, existing.id)
                if flow.hosted or local:
                    flow.migration = None
                    if existing:
                        move = local or migration_needed(db.get(NapCatBinding, existing.id), flow)
                        if move:
                            flow.migration = (existing.id, digest(existing.token))
                            data["migration"] = True
                    data["auto_connect"] = bool(
                        flow.issued_qr
                        and not flow.migration
                        and (not existing or flow.expected == qq)
                    )
            if flow.hosted and not flow.issued_qr:
                # Do not silently re-enable quick login on a previously paired instance.
                with suppress(Problem):
                    data["resume"] = await flow.client.request("QQLogin/GetQuickLoginQQ") == qq
                check_flow(scan, req)
        return data


@router.get("/status")
async def status(scan: str, req: Request):
    return await poll(scan, req)


@router.post("/refresh")
async def refresh(data: Ticket, req: Request):
    return await poll(data.scan, req, True)


@router.post("/cancel")
async def cancel(data: Ticket, req: Request):
    if data.scan in scans:
        flow = check_flow(data.scan, req)
        async with hub.lock("webui", flow.key):
            release(data.scan)
    return {"ok": True}


@router.post("/retention")
async def retention(data: Retention, req: Request, user=Depends(admin)):
    flow = check_flow(data.scan, req)
    async with hub.lock("webui", flow.key):
        check_flow(data.scan, req)
        require(flow.hosted and flow.bound, "仅限已配对的个人 QQ。", 409)
        require(connection_status(flow)["phase"] == "connected", "请等待 QQ 上线。", 409)
        await same_qq(flow)
        check_flow(data.scan, req)
        require(connection_status(flow)["phase"] == "connected", "连接已断开，请重新确认。", 409)
        await flow.client.resume(flow.seen, data.enabled)
        log(
            "connection",
            "已开启重启后恢复 QQ 登录" if data.enabled else "已关闭重启后恢复 QQ 登录",
            flow.bound,
            actor=user.name,
        )
        return {"enabled": data.enabled}


def client_row(a, base):
    return {
        "name": f"caibao-{a.id}",
        "enable": True,
        "url": f"{base}/onebot/{a.id}",
        "messagePostFormat": "array",
        "reportSelfMessage": False,
        "reconnectInterval": 5000,
        "token": reveal(a.token),
        "debug": False,
        "heartInterval": 30000,
    }


def configured(config, wanted):
    """Recognize our own settings on retry. Never replace someone else's client."""
    rows = config["network"]["websocketClients"]
    matches = [
        row for row in rows if row.get("name") == wanted["name"] or row.get("url") == wanted["url"]
    ]
    if not matches:
        return False
    require(len(matches) == 1, CONFLICT, 409)
    found = matches[0]
    require(
        found.get("url") == wanted["url"]
        and found.get("enable") is True
        and found.get("messagePostFormat") == "array"
        and isinstance(found.get("token"), str)
        and hmac.compare_digest(found["token"].encode(), wanted["token"].encode()),
        CONFLICT,
        409,
    )
    return True


async def same_qq(flow):
    status = await flow.client.state()
    require(status["isLogin"], "电脑 QQ 已离线，未确认接入。", 409)
    person = await flow.client.personal()
    require(person["qq"] == flow.seen, CHANGED, 409)
    return person


def migration_needed(binding, flow):
    if not flow.hosted or (binding and binding.endpoint == flow.key):
        return False
    addresses = hosted.WINDOWS_ADDRESSES if hosted.desktop else hosted.ADDRESSES
    require(
        not binding or binding.endpoint not in {digest(url) for url in addresses},
        "此 QQ 已绑定其他登录位置，请从原账号的登录管理进入。",
        409,
    )
    return True


def former_client(config, wanted, local, endpoint):
    """Only a confirmed return to the same endpoint can replace our previous secret."""
    if not local or not local.former_digest or endpoint != local.former_endpoint:
        return None
    matches = [
        (i, item)
        for i, item in enumerate(config["network"]["websocketClients"])
        if item.get("name") == wanted["name"] or item.get("url") == wanted["url"]
    ]
    if len(matches) != 1:
        return None
    index, row = matches[0]
    if (
        row.get("name") == wanted["name"]
        and row.get("url") == wanted["url"]
        and row.get("messagePostFormat") == "array"
        and isinstance(row.get("token"), str)
        and hmac.compare_digest(digest(row["token"]), local.former_digest)
    ):
        return index
    return None


def reserve(flow, person, config, base, migrate):
    # Keep a stable id and token if the network dies after SetConfig. A reservation is
    # offline and cannot accept a socket until independent config read-back succeeds.
    with DB.begin() as db:
        if flow.hosted:
            bound = db.scalar(
                select(Account.qq).join(NapCatBinding).filter(NapCatBinding.endpoint == flow.key)
            )
            require(not bound or bound == flow.seen, "该位置已绑定其他 QQ，请核对账号。", 409)
        a = db.scalar(select(Account).filter_by(qq=flow.seen))
        existing = a is not None
        if a is None:
            a = Account(
                qq=flow.seen,
                nickname=person["nickname"],
                token=seal(secrets.token_urlsafe(32)),
                policy=Policy().model_dump(),
            )
            db.add(a)
            db.flush()
        local = db.get(IcalinguaBinding, a.id)
        require(a.enabled or local, "此 QQ 已停止接入，请先在账号卡片上启用。", 409)
        require(a.qq not in icalingua.workers, "请先停止该 QQ 的 Icalingua++ 连接。", 409)
        binding = db.get(NapCatBinding, a.id)
        move = bool(local or (existing and migration_needed(binding, flow)))
        require(
            move == migrate and (not move or flow.migration == (a.id, digest(a.token))),
            "迁移需要核对原账号，请重新打开扫码登录并确认。",
            409,
        )
        if move:
            require(
                a.id not in onebot.links and not a.online,
                "请先关闭原设备上的消息连接，再迁移此 QQ。",
                409,
            )
            # Icalingua++ already revoked the old token on switch. Keep the new
            # one stable across interrupted SetConfig/read-back attempts.
            if not local or (binding and binding.endpoint != flow.key):
                a.token = seal(secrets.token_urlsafe(32))
            a.login_url = ""
            if binding:
                binding.endpoint = flow.key
                binding.configured = False
        wanted = client_row(a, base)
        replace = former_client(config, wanted, local, flow.key) if move else None
        exists = replace is None and configured(config, wanted)
        if binding:
            require(
                binding.endpoint == flow.key, "此 QQ 已绑定其他实例，请使用原实例重新连接。", 409
            )
        else:
            require(
                a.id not in onebot.links,
                "此 QQ 已有手动连接。请先在 NapCat 关闭原连接，再重新接入。",
                409,
            )
            binding = NapCatBinding(
                account=a.id, endpoint=flow.key, qq_version=person["qq_version"]
            )
            db.add(binding)
        if not exists:
            require(a.id not in onebot.links, "此账号已有活动连接，请核对登录实例。", 409)
            binding.configured = False
    hub.push("accounts", a.id)
    return a.id, wanted, exists, replace


@router.post("/bind")
async def bind(data: Bind, req: Request, user=Depends(admin)):
    flow = check_flow(data.scan, req)
    async with hub.lock("webui", flow.key), hub.lock("pair", data.qq):
        check_flow(data.scan, req)
        require(flow.seen == data.qq, CHANGED, 409)
        if flow.bound is not None:
            return connection_status(flow)
        base = reverse_base()
        await same_qq(flow)
        config = await flow.client.config()
        person = await same_qq(flow)
        check_flow(data.scan, req)
        active = identity(session_token(req))
        require(active and active.role == "admin", "管理员登录已失效", 403)
        aid, wanted, exists, replace = reserve(flow, person, config, base, data.migrate)
        if data.migrate:
            log("connection", "已迁移 QQ，原设备的消息连接令牌已失效", aid, actor=user.name)
        if not exists:
            # The WebUI only has a whole-document setter. Refuse concurrent edits.
            require(
                await flow.client.config() == config, "NapCat 配置已变化，请重新确认接入。", 409
            )
            await same_qq(flow)
            check_flow(data.scan, req)
            clients = config["network"]["websocketClients"]
            if replace is None:
                clients.append(wanted)
            else:
                clients[replace].update(token=wanted["token"], enable=True)
            await flow.client.save(config)
        saved = await flow.client.config()
        require(configured(saved, wanted), "未读回财宝连接，账号保持离线，请检查 NapCat 后重试。")
        await same_qq(flow)
        with DB.begin() as db:
            a = one(db, Account, aid)
            b = one(db, NapCatBinding, aid)
            local = db.get(IcalinguaBinding, aid)
            require(
                (a.enabled or local) and a.qq == data.qq and b.endpoint == flow.key, CHANGED, 409
            )
            if local:
                require(data.migrate and a.qq not in icalingua.workers, CHANGED, 409)
                a.enabled = True
                db.delete(local)
            b.configured = True
            b.qq_version = person["qq_version"]
        if local:
            icalingua.remove_profile(local.profile)
        flow.bound = aid
        log("connection", "已核对电脑 QQ 身份及连接配置，等待协议握手", aid, actor=user.name)
        hub.push("accounts", aid)
        return connection_status(flow)
