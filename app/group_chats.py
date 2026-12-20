"""One-shot creation of a new group with operator-confirmed existing friends."""

import asyncio
import json
from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import Field, StrictBool
from sqlalchemy import select

from . import group_batches as groups
from . import napcat_friends, onebot
from .auth import staff
from .core import Problem, digest, hub, log, one, require
from .db import DB, GroupCreation, now
from .outreach import FriendSelection, friend_rows
from .schemas import Form, Policy

router = APIRouter(prefix="/api/accounts/{aid}/group-chats")
UNSUPPORTED = "此连接暂不支持发起群聊。请使用已更新的财宝托管 QQ 登录。"
CHANGED = "所选好友、账号或连接已变化，请同步好友后重新核对。"
LOST = "未收到确定的建群回执。请在 QQ 或群组管理同步核对，不会自动重试。"


class Preview(FriendSelection):
    name: Annotated[str, Field(min_length=1, max_length=30, pattern=r"^[^\x00-\x1f\x7f]+$")]


class Confirm(Form):
    preview: groups.Key
    confirmed: StrictBool


@dataclass
class Draft:
    batch: groups.Batch
    data: Preview
    signature: str


previews: dict[int, Draft] = {}


def expire(aid, key):
    draft = previews.get(aid)
    if draft and draft.batch.key == key:
        del previews[aid]


def check_friends(db, b, data):
    rows = friend_rows(db, b.aid, data)
    require(len(rows) >= 2, "请至少选择两位好友。", 422)
    require(
        all(
            c.listed and c.qq != b.qq and c.consent not in ("blocked", "unsubscribed") for c in rows
        ),
        CHANGED,
        409,
    )
    return [dict(qq=c.qq, name=c.alias or c.name or c.qq) for c in rows]


def check_duplicate(db, aid, signature, policy):
    recent = (
        select(GroupCreation.id)
        .filter_by(account=aid, signature=signature)
        .where(
            GroupCreation.created >= now() - Policy(**policy).dedup_seconds,
            GroupCreation.state.in_(("created", "uncertain")),
        )
        .limit(1)
    )
    require(not db.scalar(recent), "近期已有相同建群操作，请先同步群列表核实，勿重复邀请。", 409)


async def exchange(draft, submit):
    b, data = draft.batch, draft.data
    members = [f.qq for f in data.friends]
    packet = dict(qq=b.qq, members=members, name=data.name)
    if submit:
        packet.update(confirmed=True, operation=b.key)
    require(set(members) <= await onebot.friend_numbers(b.aid), CHANGED, 409)
    attempt = None
    async with groups.authorized(b) as client:
        require(client and b.pipe, UNSUPPORTED, 409)

        async def identify():
            nonlocal attempt
            qq, _ = await client.identity()
            require(qq == b.qq, CHANGED, 409)
            with DB.begin() as db:
                account = groups.verify(db, b)
                check_friends(db, b, data)
                if submit:
                    require(now() < b.expires, "建群预览已过期，请重新核对。", 409)
                    # Persist before the single write. An interruption after this
                    # point can never cause a replay on restart or a second click.
                    if attempt is None:
                        check_duplicate(db, b.aid, draft.signature, account.policy)
                        attempt = GroupCreation(
                            account=b.aid,
                            actor=b.actor,
                            operation=b.key,
                            signature=draft.signature,
                            count=len(members),
                            state="uncertain",
                        )
                        db.add(attempt)
            return qq

        try:
            result = await b.pipe.request(
                "create_chat" if submit else "check_chat",
                packet,
                identify,
                timeout=30 if submit else 15,
            )
            if (
                not isinstance(result, dict)
                or result.get("qq") != b.qq
                or result.get("version") != 1
            ):
                raise Problem(CHANGED)
        except Exception:
            if not attempt or not attempt.id:
                raise
            result = {"state": "uncertain"}
    state = result.get("state")
    reasons = {
        "unsupported": UNSUPPORTED,
        "account": CHANGED,
        "changed": CHANGED,
        "busy": "QQ 正在处理其他操作，请稍后再试。",
        "invalid": "请核对群名及好友名单。",
        "unavailable": "暂时未能核对 QQ 好友关系，请同步后再试。",
    }
    if not submit:
        require(state == "ready", reasons.get(state, CHANGED), 409)
        return
    require(attempt and attempt.id, CHANGED, 409)
    group, reason = "", LOST
    if (
        state == "created"
        and isinstance(result.get("group"), str)
        and onebot.QQ.fullmatch(result["group"])
    ):
        group = result["group"]
        reason = "QQ 已返回新群号，好友是否加入请以群成员列表为准。"
    elif state in reasons or state == "rejected":
        reason = reasons.get(state, "QQ 未受理本次建群，请在 QQ 核对建群条件。")
        if state == "rejected" and type(result.get("code")) is int:
            reason += f"（返回码 {result['code']}）"
        state = "failed"
    else:
        state = "uncertain"
    with DB.begin() as db:
        row = one(db, GroupCreation, attempt.id)
        row.state, row.group = state, group
    log(
        "review",
        f"发起群聊 #{attempt.id} · 邀请 {len(members)} 位好友 · " + reason,
        b.aid,
        "info" if group else "warning",
        b.actor,
    )
    return dict(state=state, group=group, reason=reason)


@router.post("/check")
async def check(aid: int, data: Preview, req: Request, u=Depends(staff)):
    lock = hub.lock("group-service", aid)
    require(not lock.locked(), "此账号正在核对群操作，请稍后再试。", 409)
    async with lock:
        with DB() as db:
            account, endpoint, peer = groups.connection(db, aid)
            pipe = napcat_friends.group_pipe(endpoint)
            require(endpoint and pipe, UNSUPPORTED, 409)
            b = groups.Batch(
                aid, account.qq, endpoint, u.name, groups.owner(req), peer, [], pipe=pipe
            )
            members = check_friends(db, b, data)
            signature = digest(json.dumps([data.name, sorted(f.qq for f in data.friends)]))
            check_duplicate(db, aid, signature, account.policy)
        draft = Draft(b, data, signature)
        await exchange(draft, False)
        b.expires = now() + 300
        previews[aid] = draft
        asyncio.get_running_loop().call_later(301, expire, aid, b.key)
        return dict(preview=b.key, qq=b.qq, name=data.name, members=members)


@router.post("/create")
async def create(aid: int, data: Confirm, req: Request, u=Depends(staff)):
    require(data.confirmed, "请确认所选好友同意本次群聊邀请。", 422)
    async with hub.lock("group-service", aid):
        draft = previews.get(aid)
        require(
            draft
            and draft.batch.owner == groups.owner(req)
            and draft.batch.key == data.preview
            and draft.batch.expires > now(),
            "预览已使用、已过期或不属于当前会话，请重新核对。",
            409,
        )
        del previews[aid]
        with DB() as db:
            groups.verify(db, draft.batch)
            check_friends(db, draft.batch, draft.data)
        return await exchange(draft, True)


@router.get("")
def recent(aid: int, u=Depends(staff)):
    with DB() as db:
        rows = db.scalars(
            select(GroupCreation).filter_by(account=aid).order_by(GroupCreation.id.desc()).limit(5)
        )
        return [r.fields("operation", "signature", "actor", "account") for r in rows]
