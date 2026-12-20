"""Confirmed QQ operations over a dedicated, private Linux QQ slot."""

import asyncio
import contextlib
import json
import os
import secrets
import socket
import stat
import struct
from dataclasses import dataclass
from functools import partial
from typing import Literal

from fastapi import HTTPException

from . import group_channel, hosted, napcat, onebot
from .core import Problem, digest, hub, require

OFFLINE = "本实例的好友申请通道未连接，请在账号管理中核对登录状态。"
CHANGED = "登录账号或申请内容已变更，请刷新后重新核对。"
RECEIPT_DELAYS = (2, 5)
NOTICES = {
    "busy": "此账号正在处理另一条申请，请稍后再试。",
    "offline": OFFLINE,
    "unsupported": "当前 QQ 组件不支持直接添加好友，请更新服务器 QQ 组件。",
    "invalid": "QQ 号或验证消息格式无效。",
    "mismatch": "对方的 QQ 号与查询结果不一致，已停止。",
    "closed": "对方不允许添加好友。",
    "question": "对方要求回答验证问题，请在 QQ 中核对并作答。",
    "rule": "对方设置了其他验证要求，请在 QQ 中核对。",
    "lookup": "未能核实对方的好友验证要求，未发送。",
    "profile": "QQ 未返回可核实的用户标识，请稍后重新查找。",
    "changed": CHANGED,
    "rejected": "QQ 拒绝了好友申请，请在 QQ 中核对。",
}
RECEIPTS = {
    "ack_only": "QQ 已返回对应号码的回执，外发记录尚未核实。请稍后核对，勿重复提交。",
    "outgoing": "QQ 发送端已查到本次申请。是否送达请以对方的“新朋友”为准。",
    "missing": "QQ 发送端未查到本次申请的外发记录，尚未证实发出。财宝不会自动重发。",
    "earlier": "QQ 只查到上一次申请时段的记录，这次未证实发出。请勿重复提交。",
    "outside": "QQ 有该号码的其他外发记录，但时间不符，不能作为本次发送凭据。",
    "overlap": "两次申请的时间过近，QQ 记录无法区分。请勿重复提交。",
    "unmatched": "QQ 有同期外发记录，但未能核实对应号码。请在发送账号的 QQ 中核对。",
    "flagged": "QQ 将本次申请标为可疑，未确认送达。请在 QQ 查看提示，财宝不会重发。",
    "verify_info": "QQ 回执附有验证信息，尚未证实发出。请在发送账号的 QQ 查看验证提示。",
    "unavailable": "暂时未能读取 QQ 外发记录，请稍后再核对。财宝不会自动重发。",
    "verification": "QQ 要求额外验证，请在本人 QQ 查看提示。财宝不会自动重发。",
    "declined": "QQ 外发记录显示申请未通过，已停止后续提交。",
}
channels = {}
group_channels = {}
GROUP_OFFLINE = "此账号的群服务未连接，请在账号管理核对在线状态并更新服务器 QQ 组件。"
servers = []


class Rejected170(Problem):
    """Only an explicit numeric 170 from the confirmed add operation."""


class Unverified(Problem):
    """Only client-side status labels, never raw QQ diagnostics."""


def notice(frame):
    reason = NOTICES.get(frame.get("state"), "未获得有效的好友验证要求，未发送。")
    code = frame.get("code")
    if type(code) is int and 0 < abs(code) < 2**31:
        return f"{reason}（QQ 返回码 {code}）"
    return reason


class Channel:
    """One private socket per managed instance. Never replay a write on reconnect."""

    offline = OFFLINE

    def __init__(self, writer):
        self.writer = writer
        self.pending = None

    async def rpc(self, packet):
        if self.pending or self.writer.is_closing():
            raise Problem(self.offline)
        self.pending = asyncio.get_running_loop().create_future()
        try:
            async with asyncio.timeout(20):
                self.writer.write(json.dumps(packet, ensure_ascii=False).encode() + b"\n")
                await self.writer.drain()
                reply = await self.pending
                if not reply or reply.get("id") != packet["id"]:
                    raise Problem(self.offline)
                return reply
        except asyncio.CancelledError:
            self.writer.close()
            raise
        except (TimeoutError, OSError, Problem) as exc:
            self.writer.close()
            raise Problem(self.offline) from exc
        finally:
            self.pending = None


class GroupChannel(Channel):
    offline = GROUP_OFFLINE

    def __init__(self, writer):
        super().__init__(writer)
        self.lock = asyncio.Lock()

    async def request(self, action, packet, verify, timeout):
        async with asyncio.timeout(timeout), self.lock:
            return await group_channel.request(action, packet, verify, self.rpc)


def managed(endpoint):
    return (
        endpoint
        and not hosted.desktop
        and os.getenv("CAIBAO_QQ_FRIENDS") == "1"
        and any(digest(url) == endpoint for url in hosted.endpoints())
    )


def group_pipe(endpoint):
    if hosted.desktop and hosted.desktop.groups is not None:
        for slot, url in enumerate(hosted.endpoints(), 1):
            if digest(url) == endpoint:
                return hosted.desktop.groups.get(slot)
        return None
    return group_channels.get(endpoint)


async def accept(endpoint, reader, writer, *, groups=False):
    registry = group_channels if groups else channels
    hello = b'{"groups":1}\n' if groups else b'{"friends":1}\n'
    link = GroupChannel(writer) if groups else Channel(writer)
    recovery = None
    try:
        peer = writer.get_extra_info("socket")
        creds = peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _, uid, _ = struct.unpack("3i", creds)
        if uid != 10001 or endpoint in registry:
            return
        async with asyncio.timeout(5):
            if await reader.readline() != hello or endpoint in registry:
                return
        registry[endpoint] = link
        if not groups:
            recovery = hub.spawn(napcat.restore_slot(endpoint, link))
        hub.push("accounts")
        while line := await reader.readline():
            if groups:
                if line == b"\n":
                    continue
                if not line.startswith(group_channel.PREFIX):
                    break
                line = line[len(group_channel.PREFIX) :]
            data = json.loads(line)
            if not isinstance(data, dict) or not link.pending or link.pending.done():
                break
            link.pending.set_result(data)
    except (ValueError, OSError, TimeoutError):
        pass
    finally:
        if registry.get(endpoint) is link:
            del registry[endpoint]
            if recovery:
                recovery.cancel()
            hub.push("accounts")
        if link.pending and not link.pending.done():
            link.pending.set_result(None)
        writer.close()


async def start():
    if hosted.desktop or os.getenv("CAIBAO_QQ_FRIENDS") != "1":
        return
    for slot, url in enumerate(hosted.endpoints(), 1):
        for name in ("friends", "groups"):
            path = hosted.ROOT / f"qq{slot}" / f"{name}.sock"
            with contextlib.suppress(FileNotFoundError):
                item = path.lstat()
                if not stat.S_ISSOCK(item.st_mode) or item.st_uid != os.geteuid():
                    raise RuntimeError("QQ 通道路径异常")
                path.unlink()
            handler = partial(accept, digest(url), groups=name == "groups")
            limit = group_channel.LIMIT if name == "groups" else 4096
            server = await asyncio.start_unix_server(handler, path, limit=limit)
            os.chown(path, -1, 10001)
            os.chmod(path, 0o600 if os.geteuid() == 10001 else 0o660)
            servers.append((server, path))


async def shutdown():
    for server, path in servers:
        server.close()
        await server.wait_closed()
        with contextlib.suppress(FileNotFoundError):
            if stat.S_ISSOCK(path.lstat().st_mode):
                path.unlink()
    servers.clear()
    for registry in (channels, group_channels):
        for link in list(registry.values()):
            link.writer.close()
        registry.clear()


def channel(binding):
    if binding and binding.configured:
        return channels.get(binding.endpoint)


@dataclass(frozen=True)
class Check:
    link: Channel
    operation: str
    qq: str
    target: str
    rule: int

    async def send(self, peer, since, previous):
        try:
            result = await self.link.rpc(
                dict(
                    action="apply",
                    id=self.operation,
                    qq=self.qq,
                    target=self.target,
                    confirmed=True,
                    since=since,
                    previous=previous,
                )
            )
        except Problem as exc:
            raise onebot.ReplyLost("未收到提交回执") from exc
        if result.get("state") == "submitted":
            return
        if result.get("state") == "ack_only":
            # QQ can update its outgoing list AFTER the matching addBuddy response.
            # Poll the read-only action, never apply again, even across a disconnect.
            try:
                async with asyncio.timeout(16):
                    for delay in RECEIPT_DELAYS:
                        await asyncio.sleep(delay)
                        if (
                            peer.qq != self.qq
                            or not peer.ready
                            or onebot.links.get(peer.aid) is not peer
                        ):
                            break
                        outcome = await receipt(self.link, peer, self.target, since, previous)
                        if outcome == "outgoing":
                            return
                        if outcome != "unavailable":
                            result = {"state": outcome}
                        if outcome in ("declined", "verification", "flagged", "verify_info"):
                            break
            except (TimeoutError, Problem, HTTPException):
                pass
        if result.get("state") == "declined":
            raise Problem(RECEIPTS["declined"])
        if result.get("state") in RECEIPTS and result["state"] != "outgoing":
            raise Unverified(RECEIPTS[result["state"]])
        if (
            result.get("state") == "rejected"
            and type(result.get("code")) is int
            and result["code"] == 170
        ):
            raise Rejected170(notice(result))
        if result.get("state") in {"rejected", "changed", "offline", "busy", "invalid"}:
            raise Problem(notice(result))
        raise onebot.ReplyLost("未收到提交回执")


async def verify_login(peer):
    login = await peer.rpc("get_login_info")
    require(isinstance(login, dict) and str(login.get("user_id")) == peer.qq, CHANGED, 409)


async def receipt(link, peer, target, since, previous):
    await verify_login(peer)
    result = await link.rpc(
        dict(
            action="receipt",
            id=secrets.token_hex(16),
            qq=peer.qq,
            target=target,
            since=since,
            previous=previous,
        )
    )
    state = result.get("state")
    if state not in RECEIPTS:
        raise Problem(notice(result))
    return state


async def inspect(link, peer, ticket) -> Check | Literal["question"]:
    operation = secrets.token_hex(16)
    result = await link.rpc(
        dict(action="inspect", id=operation, qq=peer.qq, target=ticket.qq, comment=ticket.body)
    )
    rule = result.get("rule")
    if result.get("state") == "question":
        # A recipient's question is known before any write. It is distinct from
        # a challenge or an ambiguous receipt after the request was dispatched.
        await verify_login(peer)
        return "question"
    if result.get("state") != "ready" or type(rule) is not int or rule not in (0, 1):
        raise Problem(notice(result))
    await verify_login(peer)
    return Check(link, operation, peer.qq, ticket.qq, rule)
