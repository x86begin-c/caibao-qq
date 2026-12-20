"""Operator-confirmed group applications on a private Linux/Windows QQ pipe,
the local Icalingua++ transport or a supported authenticated plugin.

A check only reads group metadata. One confirmation authorizes an exact set of
tickets for a single connected personal QQ. No retries or replay on restart.
"""

import asyncio
import secrets
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, StrictBool
from sqlalchemy import select, update

from . import hosted, icalingua, napcat, napcat_friends, onebot, submission
from .auth import session_token, staff
from .core import Problem, contact, digest, error_text, hub, log, one, require, reveal
from .db import (
    DB,
    Account,
    IcalinguaBinding,
    NapCatAccess,
    NapCatBinding,
    RequestAttempt,
    Session,
    Ticket,
    User,
    now,
)
from .napcat_client import UNSUPPORTED, WebUI, parse_access
from .schemas import QQ, Form

router = APIRouter(prefix="/api/accounts/{aid}/requests/group-batch")
PLUGIN = "Plugin/ext/napcat-plugin-caibao-groups/"
OFFLINE = "请先用这个个人 QQ 登录财宝，再检查群号。"
MISSING = "此连接没有可用的入群服务。请更新财宝和配套 QQ 组件，自建实例请核对入群扩展支持。本次没有发送申请。"
LOST = "没有收到确定回执，请先同步核验。不会自动重发。"
CHANGED = "账号、群号或连接已变更，请重新检查。"
REASONS = {
    "unsupported": "此 QQ 组件不支持主动入群，请更新后重新检查。",
    "closed": "该群禁止加入",
    "full": "该群人数已满",
    "joined": "QQ 已在该群，无需重复申请",
    "not_found": "没有查到匹配的群号",
    "unknown_rule": "无法确认入群规则",
    "account": CHANGED,
    "invalid": "群号或验证内容无效",
    "unavailable": "未能读取群资料，请检查 QQ 连接",
    "busy": "同一群的操作尚未结束",
    "changed": "群资料或入群问题已改变，请重新检查",
    "answer_required": "此群需要填写入群问题答案",
}
TicketId = Annotated[int, Field(strict=True, gt=0, le=2147483647)]
Key = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]


class Recheck(Form):
    id: TicketId
    group: QQ
    verification: str = Field(max_length=100)


class Check(Form):
    ids: list[TicketId] = Field(min_length=1, max_length=100)


class Choice(Form):
    id: TicketId
    answer: str = Field(default="", max_length=100)


class Selected(Form):
    batch: Key
    confirmed: StrictBool
    items: list[Choice] = Field(min_length=1, max_length=100)


class Stop(Form):
    batch: Key


@dataclass
class Batch:
    aid: int
    qq: str
    endpoint: str | None
    actor: str
    owner: str
    peer: onebot.Peer
    items: list[dict]
    key: str = field(default_factory=lambda: secrets.token_hex(16))
    phase: str = "checking"
    error: str = ""
    stopped: bool = False
    expires: int = 0
    pipe: hosted.GroupConnection | None = None

    def view(self):
        # A notification or a group-list sync may have overtaken the receipt.
        sent = {
            r["id"]: r for r in self.items if r["state"] in ("submitted", "uncertain", "failed")
        }
        if sent:
            with DB() as db:
                for tid, reason in db.execute(
                    select(Ticket.id, Ticket.result).where(
                        Ticket.account == self.aid,
                        Ticket.id.in_(sent),
                        Ticket.status == "approved",
                        Ticket.kind == "join_group",
                    )
                ):
                    sent[tid].update(state="confirmed", reason=reason or "已核验入群")
        return dict(
            batch=self.key,
            protocol=self.peer.protocol,
            qq=self.qq,
            items=[dict(r) for r in self.items],
            phase=self.phase,
            error=self.error,
            stopped=self.stopped,
        )

    def finish(self, phase):
        self.phase = phase
        self.expires = now() + 600
        asyncio.get_running_loop().call_later(601, forget, self.aid, self.key, self.expires)
        hub.push("tickets", self.aid)


batches: dict[int, Batch] = {}


def forget(aid, key, expires):
    b = batches.get(aid)
    if b and b.key == key and b.expires == expires and b.phase not in ("checking", "sending"):
        batches.pop(aid, None)


def owner(req):
    return digest(session_token(req))


def current(aid, req, key=None):
    b = batches.get(aid)
    if b and b.expires and b.expires <= now():
        forget(aid, b.key, b.expires)
        b = None
    if key is None and (not b or b.owner != owner(req)):
        return None
    require(
        b and b.owner == owner(req) and (not key or b.key == key),
        "批次已更改或过期，请重新检查。",
        409,
    )
    return b


def connection(db, aid):
    a = one(db, Account, aid)
    peer = onebot.links.get(aid)
    if db.get(IcalinguaBinding, aid):
        require(
            a.enabled
            and a.online
            and isinstance(peer, icalingua.LocalPeer)
            and peer.ready
            and peer.aid == aid
            and peer.qq == a.qq,
            OFFLINE,
            409,
        )
        return a, None, peer
    binding = db.get(NapCatBinding, aid)
    require(
        binding and binding.configured,
        "请在财宝中扫码绑定个人 QQ，单独的 OneBot 连接不支持此功能。",
        409,
    )
    require(
        a.enabled
        and a.online
        and peer
        and peer.ready
        and peer.aid == aid
        and peer.qq == a.qq
        and peer.protocol == "napcat",
        OFFLINE,
        409,
    )
    return a, binding.endpoint, peer


def verify(db, b):
    user = db.scalar(
        select(User)
        .join(Session)
        .where(Session.token == b.owner, Session.expires > now(), User.active.is_(True))
    )
    require(
        user and user.name == b.actor and user.role != "viewer",
        "操作授权已失效，后续申请已停止。",
        403,
    )
    a, endpoint, peer = connection(db, b.aid)
    require(endpoint == b.endpoint and a.qq == b.qq and peer is b.peer, CHANGED, 409)
    if b.pipe:
        require(napcat_friends.group_pipe(endpoint) is b.pipe, CHANGED, 409)
    return a


def ticket(db, aid, tid, expected=None):
    t = one(db, Ticket, tid)
    require(t.account == aid and t.kind == "join_group", "仅可提交当前账号的入群申请。", 403)
    require(
        t.status == "pending" and t.subtype == "prepared" and not db.get(RequestAttempt, t.id),
        "此申请已经处理，请刷新。",
        409,
    )
    require(onebot.QQ.fullmatch(t.group) and int(t.group) <= 9007199254740991, "群号格式错误", 422)
    if expected is not None:
        require(t.group == expected["group"] and t.body == expected["body"], CHANGED, 409)
    group = contact(db, aid, "group", t.group)
    require(
        not group or (not group.listed and group.consent not in ("blocked", "unsubscribed")),
        "已在群内或此群已拒绝联系",
        409,
    )
    return t


@dataclass(frozen=True)
class PairedIdentity:
    """Only the original authenticated OneBot peer for this exact private slot."""

    peer: onebot.Peer

    async def identity(self):
        await napcat_friends.verify_login(self.peer)
        return self.peer.qq, None


@asynccontextmanager
async def authorized(b):
    if b.endpoint is None:
        yield None
        return
    native = napcat_friends.managed(b.endpoint) or (
        hosted.desktop and hosted.desktop.groups is not None
    )
    if native and b.pipe is None:
        require(b.phase == "checking", CHANGED, 409)
        b.pipe = napcat_friends.group_pipe(b.endpoint)
        require(b.pipe, MISSING if hosted.desktop else napcat_friends.GROUP_OFFLINE, 409)
    if b.pipe:
        # The native transport is already bound to the authenticated connection.
        # Opening a fresh WebUI login per preview and submission triggers login
        # throttling, especially when manually reviewing individual questions.
        with DB() as db:
            verify(db, b)
        yield PairedIdentity(b.peer)
        return
    # Only a previously paired, deployment-configured endpoint. Neither the
    # destination nor a WebUI secret is supplied by the operator's browser.
    with DB() as db:
        verify(db, b)
        base, raw = napcat.resolve(b.endpoint)
        stored = db.get(NapCatAccess, b.endpoint)
        access = parse_access(raw, base) if raw else reveal(stored.secret) if stored else ""
    require(access, "此实例没有保存管理授权，请管理员重新配对。", 409)
    await napcat.wait_for_new_credential(base)
    if b.stopped:
        yield None
        return
    client = WebUI(base)
    try:
        require(await client.authorize(access, ""), "此实例要求二次验证，暂时无法直接提交。", 409)
        yield client
    finally:
        if client.credential:
            await napcat.revoke(client)


async def exchange(client, b, row, apply=None):
    action = "apply" if apply is not None else "inspect"
    packet = {"qq": b.qq, "group": row["group"]}
    if apply is not None:
        packet.update(
            operation=secrets.token_hex(16),
            confirmed=True,
            verification=apply,
            option=row["option"],
            name=row["name"],
            question=row["question"],
        )

    async def identify():
        qq, _ = await client.identity()
        with DB() as db:
            verify(db, b)
            if apply is not None:
                t = one(db, Ticket, row["id"])
                require(
                    t.account == b.aid
                    and t.status == "pending"
                    and t.kind == "join_group"
                    and t.subtype == "sending"
                    and t.group == row["group"]
                    and t.body == row["body"],
                    CHANGED,
                    409,
                )
                g = contact(db, b.aid, "group", row["group"])
                require(
                    not g or (not g.listed and g.consent not in ("blocked", "unsubscribed")),
                    CHANGED,
                    409,
                )
        require(qq == b.qq and not b.stopped, CHANGED, 409)
        return qq

    try:
        if b.pipe:
            result = await b.pipe.request(
                action, packet, identify, timeout=46 if apply is not None else 23
            )
        else:
            result = await client.request(
                PLUGIN + action, packet, timeout=34 if apply is not None else 16
            )
    except (HTTPException, Problem) as exc:
        if error_text(exc) == UNSUPPORTED and apply is None:
            raise Problem(MISSING) from None
        raise
    if (
        not isinstance(result, dict)
        or type(result.get("version")) is not int
        or result.get("version") != 1
        or result.get("group") != row["group"]
        or result.get("qq") != b.qq
        or not isinstance(result.get("state"), str)
    ):
        raise Problem(CHANGED)
    return result


async def inspect(client, b, row):
    row.update(state="checking", reason="正在读取 QQ 群资料")
    with DB() as db:
        verify(db, b)
        ticket(db, b.aid, row["id"], row)
        if b.endpoint is None:
            # The SDK exposes addGroup but cannot pre-read a stranger group's rules.
            submission.eligible(db, b.aid, row["id"])
            row.update(state="ready", reason="", option=None, question="")
            return
    result = await exchange(client, b, row)
    state = result["state"]
    name = result.get("name", "")
    require(isinstance(name, str) and len(name) <= 100, MISSING, 502)
    row["name"] = name
    if state == "ready":
        option = result.get("option")
        question = result.get("question")
        require(
            type(option) is int
            and option in (1, 2, 4, 5)
            and isinstance(question, str)
            and len(question) <= 500,
            MISSING,
            502,
        )
        row.update(state="ready", reason="", option=option, question=question)
    elif state in ("not_found", "full", "closed", "joined", "unknown_rule", "unavailable"):
        row.update(state="skipped", reason=REASONS[state])
    else:
        raise Problem(REASONS.get(state, MISSING))


def remember(b, row, reason):
    with DB.begin() as db:
        db.execute(
            update(Ticket)
            .where(
                Ticket.id == row["id"],
                Ticket.account == b.aid,
                Ticket.kind == "join_group",
                Ticket.group == row["group"],
                Ticket.status == "pending",
                Ticket.subtype == "prepared",
                Ticket.body == row["body"],
                Ticket.result != reason,
            )
            .values(result=reason)
        )


def question_note(row):
    if row.get("option") in (4, 5):
        return "需填写入群答案 · " + (row.get("question") or "该群未返回问题，请先在 QQ 核对。")
    return ""


async def apply_one(client, b, row, answer):
    tid = row["id"]
    async with hub.lock("submit", b.aid), hub.lock("ticket", tid):
        if b.stopped:
            return
        with DB.begin() as db:
            a = verify(db, b)
            t = ticket(db, b.aid, tid, row)
            if b.endpoint is None:
                submission.eligible(db, b.aid, tid)
            submission.claim(db, a, t, b.actor)
        row.update(state="sending", reason="等待 QQ 回执")
        try:
            if b.endpoint is None:
                await b.peer.rpc("add_group", group_id=int(row["group"]), comment=answer)
                state = "submitted"
            else:
                response = await exchange(client, b, row, answer)
                state = response["state"]
            if state == "submitted":
                status, reason = "submitted", "QQ 已受理，等待入群通知或群名单核验。"
            elif (
                state == "rejected" and type(response.get("code")) is int and response["code"] != 0
            ):
                status, reason = (
                    "failed",
                    f"QQ 未确认受理，返回码 {response['code']}。请核对申请条件。",
                )
            elif state == "uncertain" and response.get("code") == 1:
                status, reason = (
                    "uncertain",
                    "QQ 返回 1，申请可能正在审核。请先同步核验，不会自动重发。",
                )
            elif state in REASONS:
                status, reason = "failed", REASONS[state]
            else:
                status, reason = "uncertain", LOST
        except asyncio.CancelledError:
            submission.finish(b.aid, tid, "uncertain", LOST, b.actor)
            raise
        except onebot.ReplyLost:
            status, reason = "uncertain", LOST
        except Problem as exc:
            if b.endpoint is None:
                status, reason = "failed", error_text(exc)
            else:
                status, reason = "uncertain", LOST
        except Exception:
            status, reason = "uncertain", LOST
        if status == "failed" and question_note(row):
            reason += " · " + question_note(row)
        result = submission.finish(b.aid, tid, status, reason, b.actor)
        row.update(state=result["state"], reason=result["reason"])
        if row["state"] not in ("submitted", "confirmed"):
            b.stopped = True


async def run(b, answers=None):
    sending = answers is not None
    try:
        async with hub.lock("group-service", b.aid), authorized(b) as client:
            for row in b.items:
                if b.stopped:
                    break
                if sending:
                    if row["id"] in answers:
                        await apply_one(client, b, row, answers[row["id"]])
                else:
                    await inspect(client, b, row)
                    remember(b, row, question_note(row) or row["reason"])
    except asyncio.CancelledError:
        b.stopped = True
        raise
    except Exception as exc:
        b.error = error_text(exc)
        b.stopped = True
    finally:
        for row in b.items:
            if (
                row["state"] in ("waiting", "checking")
                or (sending or b.stopped)
                and row["state"] == "ready"
            ):
                reason = question_note(row) or "本批次提前停止，尚未提交，请重新核对。"
                row.update(state="skipped", reason=reason)
                try:
                    remember(b, row, reason)
                except Exception:
                    b.error = b.error or "手工处理提示未保存，请从待提交列表重新核对。"
        b.finish("stopped" if b.stopped else "done" if sending else "ready")


@router.post("/recheck")
async def recheck(aid: int, data: Recheck, u=Depends(staff)):
    """Only a definite failure can be replaced, with a new record and a fresh preview."""
    require(len(data.verification.encode()) <= 255, "验证消息超过 255 个 UTF-8 字节。", 422)
    async with hub.lock("submit", aid), hub.lock("ticket", data.id):
        with DB.begin() as db:
            connection(db, aid)
            t = one(db, Ticket, data.id)
            attempt = db.get(RequestAttempt, data.id)
            require(
                t.account == aid
                and t.kind == "join_group"
                and t.group == data.group
                and t.status == "pending"
                and t.subtype == "failed"
                and attempt
                and attempt.account == aid
                and attempt.kind == t.kind
                and attempt.target == t.group
                and attempt.outcome == "failed",
                "仅明确失败的入群记录可以重新登记。请先同步核验。",
                409,
            )
            g = contact(db, aid, "group", t.group)
            require(
                not g or (not g.listed and g.consent not in ("blocked", "unsubscribed")),
                "已在群内或此群已拒绝联系",
                409,
            )
            require(
                not db.scalar(
                    select(Ticket.id)
                    .filter_by(account=aid, kind=t.kind, group=t.group, status="pending")
                    .where(Ticket.id != t.id)
                    .limit(1)
                ),
                "已有其他待处理的申请",
                409,
            )
            t.status, t.handled = "rejected", now()
            new = Ticket(
                account=aid,
                kind=t.kind,
                group=t.group,
                subtype="prepared",
                body=data.verification,
                actor=u.name,
                result=f"手工核对原记录 #{t.id}",
            )
            db.add(new)
            db.flush()
        log("review", f"入群记录 #{t.id} 手工重新登记为 #{new.id}，尚未提交", aid, actor=u.name)
        hub.push("tickets", aid)
        return new.fields("flag")


@router.post("/check")
async def check(aid: int, data: Check, req: Request, u=Depends(staff)):
    previous = batches.get(aid)
    require(
        not previous or previous.phase not in ("checking", "sending"),
        "已有批次正在处理，请先查看进度。",
        409,
    )
    with DB() as db:
        a, endpoint, peer = connection(db, aid)
        tickets = [ticket(db, aid, tid) for tid in dict.fromkeys(data.ids)]
        items = [
            dict(id=t.id, group=t.group, body=t.body, name="", state="waiting", reason="等待检查")
            for t in tickets
        ]
        batch = Batch(aid, a.qq, endpoint, u.name, owner(req), peer, items)
    batches[aid] = batch
    hub.spawn(run(batch))
    return batch.view()


@router.get("")
async def status(aid: int, req: Request, u=Depends(staff)):
    batch = current(aid, req)
    return batch.view() if batch else None


@router.post("/send")
async def send(aid: int, data: Selected, req: Request, u=Depends(staff)):
    require(data.confirmed, "请核对群号及入群要求后确认。", 422)
    b = current(aid, req, data.batch)
    require(b.phase == "ready" and not b.stopped, "批次已变更，请勿重复提交。", 409)
    ready = {r["id"]: r for r in b.items if r["state"] == "ready"}
    answers = {}
    with DB() as db:
        verify(db, b)
        for choice in data.items:
            row = ready.get(choice.id)
            require(row and choice.id not in answers, "存在重复、未检查或不可加入的群。", 422)
            ticket(db, aid, choice.id, row)
            if row["option"] in (4, 5):
                require(choice.answer, "请填写入群问题答案。", 422)
                value = choice.answer
            else:
                require(not choice.answer, "此群不需要单独的答案。", 422)
                value = row["body"]
            require(len(value.encode()) <= 255, "验证消息或答案超过 255 个 UTF-8 字节。", 422)
            answers[choice.id] = value
    b.phase, b.expires = "sending", 0
    for row in ready.values():
        if row["id"] not in answers:
            row.update(state="skipped", reason=question_note(row) or "未选择，暂不提交")
        else:
            row.update(state="waiting", reason="等待提交")
    log("review", f"已确认入群申请 {len(answers)} 条，后台逐条提交", aid, actor=u.name)
    hub.spawn(run(b, answers))
    return b.view()


@router.post("/stop")
async def stop(aid: int, data: Stop, req: Request, u=Depends(staff)):
    b = current(aid, req, data.batch)
    require(b.phase in ("checking", "sending", "ready"), "本批次已结束。", 409)
    b.stopped = True
    if b.phase == "ready":
        for row in b.items:
            if row["state"] == "ready":
                reason = question_note(row) or "本批次提前停止，尚未提交，请重新核对。"
                row.update(state="skipped", reason=reason)
                try:
                    remember(b, row, reason)
                except Exception:
                    b.error = b.error or "手工处理提示未保存，请从待提交列表重新核对。"
        b.finish("stopped")
    return b.view()
