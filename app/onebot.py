"""OneBot v11 reverse Universal WS. Only actions from api/public.md are exposed."""

import asyncio
import hmac
import re
import secrets
from contextlib import suppress
from time import perf_counter

from anyio import CancelScope
from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy import update

from .core import Problem, account, contact, error_text, hub, log, reveal
from .db import (
    DB,
    Account,
    Contact,
    IcalinguaBinding,
    NapCatBinding,
    confirm_friends,
    confirm_groups,
    now,
)

ACTIONS = frozenset(
    {
        "get_login_info",
        "get_status",
        "get_version_info",
        "get_friend_list",
        "get_stranger_info",
        "get_group_list",
        "get_group_member_info",
        "get_group_member_list",
        "set_friend_add_request",
        "set_group_add_request",
        "send_private_msg",
        "send_group_msg",
    }
)
links = {}
QQ = re.compile("[1-9][0-9]{3,15}")


class ReplyLost(Problem):
    """Transport interrupted after dispatch may already have started."""


class ProfileUnavailable(Problem):
    """Explicit failure to read one profile. Do not infer account or delivery state."""


class ProfileCallbackTimeout(ProfileUnavailable):
    """NapCat returned a complete, negative response to a profile read only."""


PROFILE_CALLBACK = (
    "Timeout: NTEvent serviceAndMethod:NodeIKernelProfileService/fetchUserDetailInfo "
    "ListenerName:NodeIKernelProfileListener/onUserDetailInfoChanged EventRet:\n"
)
PROFILE_GUARD = "QQ 资料查询异常，已停止，请核实账号状态及权限"


def callback_timeout(response):
    """Only the pinned NapCat profile listener. Never infer this from elapsed time."""
    text = response.get("message")
    if (
        not isinstance(text, str)
        or not text.startswith(PROFILE_CALLBACK)
        or response.get("wording") != text
        or response.get("msg") not in (None, "")
        or response.get("error") not in (None, "")
        or response.get("data") is not None
    ):
        return False
    # The callback may not have supplied a result yet. An error, unknown
    # field or nonzero result is never treated as a benign missing level.
    payload = text[len(PROFILE_CALLBACK) :].strip()
    return payload in ("{}", "0", "undefined", "null") or bool(
        # NapCat 4.18.42 can acknowledge the server read with source=1,
        # detail={} but never receive the member's profile change callback.
        # Match the full JSON shape. Extra fields and duplicate keys stop the task.
        re.fullmatch(
            r'\{\s*"result"\s*:\s*0'
            r'(?:,\s*"errMsg"\s*:\s*""'
            r'(?:,\s*"source"\s*:\s*1,\s*"detail"\s*:\s*\{\s*\})?'
            r")?\s*\}",
            payload,
        )
    )


class Peer:
    protocol = "napcat"
    actions = ACTIONS

    def __init__(self, ws, a):
        self.ws = ws
        self.aid = a.id
        self.qq = a.qq
        self.pending = {}
        # At most four recently viewed group rosters. Only identifiers and
        # levels remain in memory, scoped to this authenticated connection.
        self.member_levels: dict[str, tuple[float, dict[str, int | None]]] = {}
        self.replies = {}
        # A read-only check is valid only on this connection, for one operator and task.
        self.level_review: tuple[int, int, int, str, float] | None = None
        self.events = asyncio.Queue(500)
        self.ready = False

    async def rpc(self, action, **params):
        if action not in self.actions:
            raise Problem("不支持的协议动作")
        started = perf_counter()
        response = None
        ref = secrets.token_hex(12)
        future = asyncio.get_running_loop().create_future()
        self.pending[ref] = future
        try:
            async with asyncio.timeout(15):
                await self.ws.send_json({"action": action, "params": params, "echo": ref})
                response = await future
        except (WebSocketDisconnect, RuntimeError, OSError) as ex:
            raise ReplyLost("协议连接中断，需人工确认执行结果") from ex
        finally:
            self.pending.pop(ref, None)
            code = response.get("retcode") if response else None
            self.replies[action] = {
                "at": now(),
                "ms": round(1000 * (perf_counter() - started)),
                "ok": bool(response and response.get("status") == "ok" and code == 0),
                "code": code if isinstance(code, int) else None,
            }
            hub.push("capabilities", self.aid)
        if (
            response.get("status") != "ok"
            or type(response.get("retcode")) is not int
            or response.get("retcode") != 0
        ):
            raise self.failure(action, response)
        return response.get("data")

    def failure(self, action, response):
        code = response.get("retcode")
        if action == "get_stranger_info" and type(code) is int and code == 1200:
            if response.get("status") != "failed":
                return Problem("QQ 资料查询回执状态异常，请先核实账号")
            if callback_timeout(response):
                return ProfileCallbackTimeout("QQ 等级查询回调超时（1200），没有发送申请。")
            # Never expose raw diagnostic text or treat account failures as a missing level.
            note = " ".join(
                str(response.get(k) or "") for k in ("message", "wording", "msg", "error")
            )
            if re.search(
                r"验证|风控|限制|频繁|权限|登录|冻结|离线|封禁|拒绝访问|安全|断开|"
                r"captcha|verif|risk|limit|denied|forbidden|login|offline|auth|disconnect|security|banned|blocked",
                note,
                re.I,
            ):
                return Problem("QQ 资料查询出现账号、连接或权限提示，已停止，请在 QQ 中核实。")
            if response.get("data") not in (None, {}) or re.search(
                r"超时|timeout",
                note,
                re.I,
            ):
                if PROFILE_CALLBACK in note:
                    return Problem("QQ 资料回调超时且返回状态未核实，已停止，请检查账号。")
                return Problem(PROFILE_GUARD)
            return ProfileUnavailable("QQ 资料暂不可用（查询返回码 1200）")
        code = code if isinstance(code, int) else "未知"
        return Problem(f"协议端拒绝 {action}，返回码 {code}，请检查版本和权限")

    def mark(self, online, **fields):
        if links.get(self.aid) is not self:
            return
        with DB.begin() as db:
            a = db.get(Account, self.aid)
            was = a.online
            a.online = bool(online and a.enabled)
            a.seen = now()
            for k, v in fields.items():
                setattr(a, k, v)
        if a.online != was:
            log(
                "connection",
                "QQ 已在线" if a.online else "协议端报告 QQ 离线",
                self.aid,
                "info" if a.online else "warning",
            )
            hub.push("accounts", self.aid)

    async def handshake(self):
        info = await self.rpc("get_login_info")
        if (
            not isinstance(info, dict)
            or str(info.get("user_id")) != self.qq
            or {"app_id", "appid", "openid", "open_id", "user_openid"}.intersection(info)
        ):
            raise Problem("get_login_info 与绑定 QQ 不一致")
        status = await self.rpc("get_status")
        v = await self.rpc("get_version_info")
        if (
            not isinstance(v, dict)
            or v.get("app_name") != "NapCat.Onebot"
            or v.get("protocol_version") != "v11"
            or not isinstance(v.get("app_version"), str)
            or not v["app_version"].strip()
        ):
            raise Problem("仅接受个人 QQ 的 NapCat.Onebot v11 连接，协议端身份核对失败")
        version = f"NapCat.Onebot {v['app_version'][:60]} v11"
        self.ready = True
        self.mark(
            online_status(status),
            nickname=str(info.get("nickname") or "")[:100],
            version=version,
        )
        log("connection", "身份已核验 · " + (version or "未报告版本"), self.aid)
        hub.push("accounts", self.aid)

    async def monitor(self):
        await self.handshake()
        async with asyncio.TaskGroup() as group:
            group.create_task(self.consume())
            while True:
                await asyncio.sleep(45)
                self.mark(online_status(await self.rpc("get_status")))

    async def consume(self):
        from .events import process

        while True:
            data = await self.events.get()
            try:
                await process(self.aid, data)
            except Exception as exc:
                log("event", error_text(exc), self.aid, "error")

    async def listen(self):
        while True:
            data = await self.ws.receive_json()
            if not isinstance(data, dict):
                continue
            if "echo" in data:
                f = self.pending.get(str(data["echo"]))
                if f and not f.done():
                    f.set_result(data)
                continue
            if str(data.get("self_id")) != self.qq:
                raise Problem("事件账号与绑定 QQ 不一致，连接已关闭")
            if data.get("post_type") == "meta_event":
                if self.ready and data.get("meta_event_type") == "heartbeat":
                    self.mark(online_status(data.get("status")))
            elif data.get("post_type") in ("request", "message", "notice"):
                if self.events.full():
                    raise Problem("事件队列超出容量，需检查消息积压")
                self.events.put_nowait(data)

    def detach(self):
        if links.get(self.aid) is self:
            links.pop(self.aid)
            with DB.begin() as db:
                db.get(Account, self.aid).online = False
            hub.push("accounts", self.aid)
        for f in self.pending.values():
            if not f.done():
                f.set_exception(ReplyLost("回执前连接中断，结果待核实"))

    async def close(self):
        self.detach()
        with suppress(RuntimeError, OSError, WebSocketDisconnect):
            await self.ws.close()


def online_status(status):
    return (
        isinstance(status, dict)
        and status.get("online") is True
        and status.get("good", True) is not False
    )


async def connect(ws: WebSocket, aid: int):
    with DB() as db:
        a = db.get(Account, aid)
        binding = db.get(NapCatBinding, aid)
        local = db.get(IcalinguaBinding, aid)
    auth = ws.headers.get("authorization", "")
    role = ws.headers.get("x-client-role", "Universal")
    if (
        not a
        or not a.enabled
        or local is not None
        or (binding is not None and not binding.configured)
        or not hmac.compare_digest(auth.encode(), ("Bearer " + reveal(a.token)).encode())
        or ws.headers.get("x-self-id") != a.qq
        or role.lower() != "universal"
        or aid in links
    ):
        await ws.close(code=1008)
        return
    peer = Peer(ws, a)
    links[aid] = peer
    tasks = []
    try:
        await ws.accept()
        tasks = [
            asyncio.create_task(peer.listen()),
            asyncio.create_task(peer.monitor()),
        ]
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for t in done:
            t.result()
    except WebSocketDisconnect:
        pass
    except Exception as ex:
        if isinstance(ex, ExceptionGroup):
            ex = ex.exceptions[0]
        log("connection", error_text(ex), aid, "error")
    finally:
        # Drop the identity before the first await, even if the ASGI scope is cancelled.
        for t in tasks:
            t.cancel()
        peer.detach()
        with CancelScope(shield=True):
            await asyncio.gather(*tasks, return_exceptions=True)
            await peer.close()
        log(
            "connection",
            "协议连接已断开" + ("，等待协议端重连" if account(aid).enabled else ""),
            aid,
            "warning" if account(aid).enabled else "info",
        )


async def call(aid, action, **params):
    a = account(aid)
    peer = links.get(aid)
    if not a.enabled or not a.online or not peer or not peer.ready:
        raise Problem("QQ 未在线，请先接入协议端并确认登录")
    return await peer.rpc(action, **params)


async def sync(aid, kind):
    is_group = kind == "group"
    data = await call(aid, "get_group_list" if is_group else "get_friend_list")
    field = "group_id" if is_group else "user_id"
    if not isinstance(data, list) or any(
        not isinstance(x, dict) or not QQ.fullmatch(str(x.get(field))) for x in data
    ):
        raise Problem("协议端名单格式异常，已保留原名单")
    with DB.begin() as db:
        db.execute(
            update(Contact).where(Contact.account == aid, Contact.kind == kind).values(listed=False)
        )
        for x in data:
            c = contact(db, aid, kind, str(x[field]), True)
            c.listed = True
            c.name = str(x.get("group_name" if is_group else "nickname") or x[field])[:150]
            if is_group:
                c.members = int(x.get("member_count") or 0)
            elif not c.alias:
                c.alias = str(x.get("remark") or "")[:100]
        confirmed = confirm_groups(db, aid) if is_group else confirm_friends(db, aid)
    log("sync", ("群组" if is_group else "好友") + f"同步完成，共 {len(data)} 条", aid)
    hub.push("contacts", aid)
    if confirmed:
        hub.push("tickets", aid)
        source = "群列表" if is_group else "好友列表"
        log("review", f"已通过{source}核验 {confirmed} 条申请记录", aid)
    return {"count": len(data), "confirmed": confirmed}


async def stranger_name(aid, qq):
    """Only the exact requested account and its public nickname enter a preview."""
    data = await call(aid, "get_stranger_info", user_id=int(qq), no_cache=True)
    if not isinstance(data, dict) or str(data.get("user_id")) != qq:
        raise Problem("未查到匹配的 QQ 资料")
    nickname = data.get("nickname")
    if not isinstance(nickname, str) or not nickname.strip():
        raise Problem("QQ 未返回可核对的昵称")
    return " ".join(nickname.split())[:100]


async def friend_numbers(aid):
    data = await call(aid, "get_friend_list")
    if not isinstance(data, list) or any(
        not isinstance(x, dict) or not QQ.fullmatch(str(x.get("user_id"))) for x in data
    ):
        raise Problem("无法核实当前好友名单，请先同步好友")
    return {str(x["user_id"]) for x in data}


def qq_level(member):
    # NapCat's level is the rank inside the group. Only qq_level is the account level.
    level = member.get("qq_level")
    if isinstance(level, str) and level.isascii() and level.isdecimal() and len(level) <= 3:
        level = int(level)
    return level if type(level) is int and 0 < level <= 999 else None


def levels_for(peer, gid):
    if not peer or peer.protocol != "napcat":
        return {}
    entry = peer.member_levels.get(gid)
    if entry and entry[0] > perf_counter():
        return entry[1]
    peer.member_levels.pop(gid, None)
    return {}


def remember_roster(peer, gid, rows):
    if not peer or peer.protocol != "napcat":
        return
    previous = levels_for(peer, gid)
    peer.member_levels.pop(gid, None)
    if len(peer.member_levels) >= 4:
        peer.member_levels.pop(next(iter(peer.member_levels)))
    current = {}
    for row in rows:
        if row["relation"] == "available":
            qq = row["user_id"]
            row["qq_level"] = current[qq] = row["qq_level"] or previous.get(qq)
    peer.member_levels[gid] = (perf_counter() + 1800, current)


async def verify_profile_connection(peer):
    identity = await peer.rpc("get_login_info")
    if (
        not isinstance(identity, dict)
        or str(identity.get("user_id")) != peer.qq
        or not online_status(await peer.rpc("get_status"))
        or links.get(peer.aid) is not peer
        or not peer.ready
    ):
        raise Problem("QQ 身份或在线状态未通过核对，请检查账号") from None


async def read_member_level(peer, member, *, fresh=False):
    """Some member lists omit account levels. Never substitute group rank."""
    if qq_level(member) or peer.protocol != "napcat":
        return member
    qq = str(member["user_id"])
    if links.get(peer.aid) is not peer or not peer.ready:
        raise Problem("QQ 连接已变更，请刷新群成员")
    info = await peer.rpc("get_stranger_info", user_id=int(qq), no_cache=fresh)
    if not isinstance(info, dict) or str(info.get("user_id")) != qq:
        raise Problem("QQ 等级与所选成员身份不匹配")
    return {**member, "qq_level": qq_level(info) or qq_level({"qq_level": info.get("qqLevel")})}


async def complete_member_level(peer, member, *, fresh=False):
    try:
        return await read_member_level(peer, member, fresh=fresh)
    except ProfileUnavailable:
        # This read is optional only after the exact group and member were verified.
        # A different identity or an unhealthy connection still stops all writes.
        await verify_profile_connection(peer)
        return None


def member_exclusion(member, criteria):
    if criteria.exclude_managers and member.get("role") != "member":
        return "已排除群主、管理员及身份未确认的成员"
    if criteria.min_qq_level:
        level = qq_level(member)
        if level is None:
            return "未获得 QQ 等级，已按筛选条件跳过"
        if level < criteria.min_qq_level:
            return f"QQ 等级低于 {criteria.min_qq_level} 级"
    return ""


async def member_info(aid, gid, qq, admin=False):
    data = await call(
        aid, "get_group_member_info", group_id=int(gid), user_id=int(qq), no_cache=True
    )
    if (
        not isinstance(data, dict)
        or str(data.get("user_id")) != qq
        or str(data.get("group_id")) != gid
    ):
        raise Problem("无法核实群成员身份")
    if admin and data.get("role") not in ("admin", "owner"):
        raise Problem("该 QQ 不是群主或管理员")
    return data
