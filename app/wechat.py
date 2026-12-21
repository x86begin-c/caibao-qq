"""Private WeChat directory, CRM and explicit on-demand desktop reads."""

from __future__ import annotations

import re
import secrets
from collections import Counter
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import Field, StrictBool, StrictInt
from sqlalchemy import select

from .auth import admin
from .core import log, require
from .db import DB, WeChatContact, WeChatSpace, WeChatTask, now
from .schemas import Consent, Form, Kind, Name, Stage
from .wechat_link import ERRORS, connected, overview, perform, space

router = APIRouter(prefix="/api/wechat")
BAD = re.compile(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]")


class CreateSpace(Form):
    name: str = Field(min_length=1, max_length=60)


class Import(Form):
    kind: Kind
    names: list[str] = Field(min_length=1, max_length=1000)


class Change(Form):
    alias: str = Field(max_length=100)
    category: str = Field(max_length=80)
    tags: list[Name] = Field(max_length=32)
    stage: Stage
    notes: str = Field(max_length=2000)
    proof: str = Field(max_length=300)
    consent: Consent
    follow_at: StrictInt = Field(ge=0, le=32_503_680_000)
    pinned: StrictBool
    starred: StrictBool
    muted: StrictBool


class Organize(Form):
    ids: list[StrictInt] = Field(min_length=1, max_length=500)
    category: str | None = Field(None, max_length=80)
    tags: list[Name] | None = Field(None, max_length=32)
    starred: StrictBool | None = None
    pinned: StrictBool | None = None
    muted: StrictBool | None = None


def visible_name(value):
    return (
        isinstance(value, str)
        and 0 < len(value) <= 128
        and value == value.strip()
        and not BAD.search(value)
    )


def member(db, sid, cid):
    c = db.get(WeChatContact, cid)
    require(c and c.space == sid, "找不到该微信联系人", 404)
    return c


def insert(db, s, kind, names, live):
    """A partial or empty UI snapshot must never erase CRM records or grant consent."""
    require(
        isinstance(names, list) and len(names) <= 30000 and all(visible_name(v) for v in names),
        "名单格式异常，请检查名称或联系人数量",
        422,
    )
    counts = Counter(names)
    existing = {
        c.name: c for c in db.scalars(select(WeChatContact).filter_by(space=s.id, kind=kind))
    }
    added = 0
    checked = now()
    for name, n in counts.items():
        row = existing.get(name)
        if not row:
            row = WeChatContact(space=s.id, kind=kind, name=name)
            db.add(row)
            added += 1
        if live:
            row.checked = checked
            row.ambiguous = n > 1
    if live:
        if kind == "user":
            s.synced_friends = checked
        else:
            s.synced_groups = checked
    return {"count": len(counts), "added": added, "duplicates": len(names) - len(counts)}


@router.get("")
async def spaces(u=Depends(admin)):
    with DB() as db:
        return [
            {
                "id": s.id,
                "name": s.name,
                "category": s.category,
                "bound": bool(s.identity),
                "desktop": overview(s.id),
            }
            for s in db.scalars(select(WeChatSpace).filter_by(owner=u.id).order_by(WeChatSpace.id))
        ]


@router.post("")
async def create(data: CreateSpace, u=Depends(admin)):
    with DB.begin() as db:
        require(not BAD.search(data.name), "工作区名称无效")
        require(
            not db.scalar(select(WeChatSpace.id).filter_by(owner=u.id, name=data.name)),
            "已存在同名工作区",
            409,
        )
        s = WeChatSpace(owner=u.id, name=data.name, salt=secrets.token_hex(24))
        db.add(s)
        db.flush()
        sid = s.id
    return {"id": sid}


def snapshot(sid, u):
    with DB() as db:
        s = space(db, sid, u)
        return {
            "id": s.id,
            "name": s.name,
            "category": s.category,
            "bound": bool(s.identity),
            "desktop": overview(sid),
            "synced_friends": s.synced_friends,
            "synced_groups": s.synced_groups,
        }


@router.get("/{sid}")
async def status(sid: int, u=Depends(admin)):
    return snapshot(sid, u)


@router.get("/{sid}/contacts")
async def contacts(sid: int, u=Depends(admin)):
    with DB() as db:
        space(db, sid, u)
        return [
            r.fields()
            for r in db.scalars(
                select(WeChatContact)
                .filter_by(space=sid)
                .order_by(
                    WeChatContact.pinned.desc(), WeChatContact.starred.desc(), WeChatContact.id
                )
            )
        ]


@router.post("/{sid}/contacts")
async def upload(sid: int, data: Import, u=Depends(admin)):
    with DB.begin() as db:
        s = space(db, sid, u)
        return insert(db, s, data.kind, data.names, False)


@router.put("/{sid}/contacts/{cid}")
async def edit(sid: int, cid: int, data: Change, u=Depends(admin)):
    require(data.consent != "allowed" or data.proof, "请填写联系授权依据")
    with DB.begin() as db:
        space(db, sid, u)
        c = member(db, sid, cid)
        changed = c.consent != data.consent
        for key, value in data.model_dump().items():
            setattr(c, key, value)
    if changed:
        log("consent", "已更新微信联系授权", actor=u.name, notify=False)
    return c.fields()


@router.post("/{sid}/organize")
async def organize(sid: int, data: Organize, u=Depends(admin)):
    fields = data.model_dump(exclude={"ids"}, exclude_none=True)
    require(fields, "请选择整理方式")
    with DB.begin() as db:
        space(db, sid, u)
        people = list(
            db.scalars(
                select(WeChatContact).filter_by(space=sid).where(WeChatContact.id.in_(data.ids))
            )
        )
        require(len(people) == len(data.ids), "名单重复或已变化", 409)
        for person in people:
            for k, v in fields.items():
                setattr(person, k, v)
    return {"updated": len(people)}


def verified(sid):
    peer = connected(sid)
    require(peer.verified, "请先核对当前微信账号", 409)
    return peer


def safe_rows(data, fields, limit):
    require(isinstance(data, list) and len(data) <= limit, ERRORS["invalid"], 409)
    for row in data:
        require(
            isinstance(row, dict)
            and set(row) == set(fields)
            and all(isinstance(row[k], str) and len(row[k]) <= v for k, v in fields.items()),
            ERRORS["invalid"],
            409,
        )
    return data


@router.post("/{sid}/group-picker")
async def start_group(sid: int, data: Form, u=Depends(admin)):
    with DB() as db:
        space(db, sid, u)
    reply = await perform(verified(sid), "picker")
    require(reply == "review", ERRORS["invalid"], 409)
    return {"detail": "请在电脑微信核对选人窗口并确认成员。财宝没有发出邀请。"}


@router.post("/{sid}/read/{action}")
async def read(
    sid: int,
    action: Literal["friends", "groups", "inbox", "requests"],
    data: Form,
    u=Depends(admin),
):
    with DB() as db:
        space(db, sid, u)
    result = await perform(verified(sid), action)
    if action in {"friends", "groups"}:
        with DB.begin() as db:
            s = space(db, sid, u)
            return insert(db, s, "user" if action == "friends" else "group", result, True)
    if action == "inbox":
        return {"items": safe_rows(result, {"name": 128, "preview": 500, "time": 64}, 500)}
    return {"items": safe_rows(result, {"text": 500}, 100)}


@router.post("/{sid}/contacts/{cid}/{action}")
async def inspect(
    sid: int,
    cid: int,
    action: Literal[
        "members", "common", "history", "open", "pin", "unpin", "mute", "unmute", "star", "unstar"
    ],
    data: Form,
    u=Depends(admin),
):
    with DB() as db:
        space(db, sid, u)
        c = member(db, sid, cid)
        require(not c.ambiguous, "该名称存在重复，请先在微信中设置独立备注", 409)
        require(action != "members" or c.kind == "group", "请指定群聊")
        require(action != "common" or c.kind == "user", "请指定好友")
        require(action not in {"star", "unstar"} or c.kind == "user", "只有好友可以设为星标")
    result = await perform(verified(sid), action, {"name": c.name, "kind": c.kind})
    if action in {"members", "common"}:
        require(
            isinstance(result, list)
            and len(result) <= 3000
            and all(visible_name(x) for x in result),
            ERRORS["invalid"],
            409,
        )
        return {"items": result}
    if action == "history":
        return {"items": safe_rows(result, {"sender": 128, "text": 2000, "type": 64}, 30)}
    require(result == "review", ERRORS["invalid"], 409)
    return {"detail": "请在电脑微信核对操作结果"}


@router.delete("/{sid}")
async def remove(sid: int, u=Depends(admin)):
    from .wechat_link import links, pending

    with DB.begin() as db:
        item = space(db, sid, u)
        require(sid not in links and sid not in pending, "请先断开微信助手或取消配对", 409)
        require(
            not db.scalar(select(WeChatTask.id).filter_by(space=sid).limit(1))
            and not db.scalar(select(WeChatContact.id).filter_by(space=sid).limit(1)),
            "仅支持移除空工作区",
            409,
        )
        db.delete(item)
    return {"removed": True}
