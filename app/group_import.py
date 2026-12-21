"""Transfer group *candidates* within a channel. Never copy permissions or join on import."""

import json
import secrets
from collections import defaultdict
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import Field, StrictBool, StrictInt, StringConstraints
from sqlalchemy import select

from . import onebot
from .applications import BLOCKED, batch_rows
from .auth import admin, staff
from .core import digest, hub, log, require
from .db import (
    DB,
    Account,
    Contact,
    IcalinguaBinding,
    Ticket,
    WeChatContact,
    WeChatSpace,
    WeChatTask,
    now,
)
from .schemas import ApplicationBatch, Form
from .wechat import BAD

router = APIRouter(prefix="/api")
Channel = Literal["qq", "wechat"]
Id = Annotated[StrictInt, Field(gt=0, le=2_147_483_647)]


class Categories(Form):
    channel: Channel
    ids: list[Id] = Field(min_length=1, max_length=500)
    category: str = Field(max_length=48, pattern=r"^[^\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]*$")


class Transfer(Form):
    channel: Channel
    source: Id
    targets: list[Id] = Field(min_length=1, max_length=50)
    exclude: list[Id] = Field(default_factory=list, max_length=500)
    history: StrictBool = False
    verification: str = Field(default="", max_length=100)


class Import(Transfer):
    keys: list[Annotated[str, StringConstraints(pattern=r"^[0-9]{1,20}$")]] = Field(
        min_length=1, max_length=10000
    )
    snapshot: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirmed: StrictBool


def accounts(db, channel, ids, user):
    model = Account
    if channel == "wechat":
        require(user.role == "admin", "仅管理员可使用微信工作区", 403)
        model = WeChatSpace
    stmt = select(model).where(model.id.in_(ids))
    if channel == "wechat":
        stmt = stmt.where(WeChatSpace.owner == user.id)
    found = {x.id: x for x in db.scalars(stmt)}
    require(len(found) == len(ids), "账号不存在、重复或没有权限", 404)
    return found


@router.put("/account-categories")
async def classify(data: Categories, u=Depends(admin)):
    with DB.begin() as db:
        affected = accounts(db, data.channel, data.ids, u)
        for item in affected.values():
            item.category = data.category
    hub.push("accounts" if data.channel == "qq" else "wechat")
    return {"updated": len(affected)}


def qq_groups(db, source, relevant, history):
    groups = list(
        db.scalars(
            select(Contact)
            .filter_by(account=source, kind="group", listed=True)
            .order_by(Contact.id)
        )
    )
    by_number = {c.qq: c for c in groups}
    state = defaultdict(dict)
    for aid, number, listed, consent in db.execute(
        select(Contact.account, Contact.qq, Contact.listed, Contact.consent).where(
            Contact.account.in_(relevant), Contact.kind == "group"
        )
    ):
        if number in by_number:
            if listed:
                state[number][aid] = "joined"
            elif consent in BLOCKED:
                state[number][aid] = "blocked"
    requests = select(Ticket.account, Ticket.group, Ticket.status, Ticket.subtype).where(
        Ticket.account.in_(relevant), Ticket.kind == "join_group"
    )
    if not history:
        requests = requests.where(Ticket.status == "pending")
    for aid, number, status, subtype in db.execute(requests):
        if number not in by_number or state[number].get(aid) in {"joined", "blocked"}:
            continue
        if status == "pending":
            state[number][aid] = "pending" if subtype == "prepared" else "applied"
        elif history:
            state[number].setdefault(aid, "previous")
    return groups, state


def wx_groups(db, source, relevant):
    # pywechat returns visible names. Preserve ambiguous names for the report,
    # never use a nickname as a group number or claim a membership from a name.
    groups = list(
        db.scalars(
            select(WeChatContact).filter_by(space=source, kind="group").order_by(WeChatContact.id)
        )
    )
    names = {g.name for g in groups}
    state = defaultdict(dict)
    for sid, name in db.execute(
        select(WeChatContact.space, WeChatContact.name).where(
            WeChatContact.space.in_(relevant), WeChatContact.kind == "group"
        )
    ):
        if name in names:
            state[name][sid] = "listed"
    for sid, rows in db.execute(
        select(WeChatTask.space, WeChatTask.rows)
        .filter_by(action="join")
        .where(WeChatTask.space.in_(relevant))
        .execution_options(yield_per=25)
    ):
        for item in rows:
            if item["name"] in names and item["state"] in {"waiting", "confirmed"}:
                state[item["name"]].setdefault(
                    sid, "pending" if item["state"] == "waiting" else "recorded"
                )
    return groups, state


def plan(db, data, user):
    qq = data.channel == "qq"
    ids = [data.source, *data.targets, *data.exclude]
    require(len(set(ids)) == len(ids), "来源、目标和排除账号应互不重复")
    require(qq or not data.verification, "微信加群请在微信中手工核实")
    require(not BAD.search(data.verification), "验证消息含有无效字符")
    found = accounts(db, data.channel, ids, user)
    direct = set()
    if qq:
        groups, state = qq_groups(db, data.source, ids[1:], data.history)
        direct = set(
            db.scalars(
                select(IcalinguaBinding.account).where(IcalinguaBinding.account.in_(data.targets))
            )
        )
    else:
        groups, state = wx_groups(db, data.source, ids[1:])
    rows = []
    for group in groups:
        number = group.qq if qq else ""
        marks = state[number if qq else group.name]
        exclude = [aid for aid in data.exclude if marks.get(aid) and marks[aid] != "blocked"]
        reason = ""
        if group.consent in BLOCKED:
            reason = "blocked"
        elif qq and not onebot.QQ.fullmatch(number):
            reason = "invalid"
        elif not qq and group.ambiguous:
            reason = "duplicate"
        elif exclude:
            reason = "excluded"
        text = data.verification.replace("{群号}", number)
        if not reason and (len(text) > 100 or len(text.encode()) > 255):
            reason = "long"
        reasons = {}
        for target in data.targets:
            code = marks.get(target) or reason
            if not code and target in direct and not 10000 <= int(number) <= 0xFFFFFFFF:
                code = "invalid"
            if code:
                reasons[target] = code
        rows.append(
            {
                "key": str(group.id),
                "number": number,
                "name": group.name,
                "alias": group.alias,
                "category": group.category,
                "tags": group.tags,
                "members": group.members if qq else 0,
                "reasons": reasons,
                "excluded": exclude,
                "available": [a for a in data.targets if a not in reasons],
            }
        )
    # Prevent a stale preview from registering an extra recipient after a sync or
    # a role change. No client-supplied QQ identifier or free-text WeChat name.
    payload = [
        user.id,
        data.channel,
        data.source,
        data.targets,
        data.exclude,
        data.verification,
        data.history,
        rows,
    ]
    stamp = digest(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    return found, rows, stamp


@router.post("/group-import/preview")
async def preview(data: Transfer, u=Depends(staff)):
    with DB() as db:
        _, items, stamp = plan(db, data, u)
    return {"items": items, "snapshot": stamp}


def prepare_qq(db, account, selected, verification, actor):
    for offset in range(0, len(selected), 100):
        numbers = [r["number"] for r in selected[offset : offset + 100]]
        request = ApplicationBatch(
            kind="join_group", numbers=numbers, verification=verification, preview=False
        )
        rows = batch_rows(db, account, request, {}, actor)
        require(all("id" in row for row in rows), "群申请状态已变化，请重新预览", 409)


def prepare_wechat(db, sid, selected):
    for offset in range(0, len(selected), 200):
        tasks = [
            {"name": r["name"], "kind": "group", "state": "waiting", "detail": "", "at": 0}
            for r in selected[offset : offset + 200]
        ]
        db.add(
            WeChatTask(
                space=sid,
                action="join",
                state="draft",
                body="",
                next_at=now(),
                interval=0,
                detail="请向群成员索取邀请或在微信扫码，核实入群后在此登记。群名称仅作参考。",
                rows=tasks,
                request_key=secrets.token_hex(32),
            )
        )


@router.post("/group-import/register")
async def register(data: Import, u=Depends(staff)):
    require(data.confirmed, "请先核对来源、目标与群聊清单")
    keys = set(data.keys)
    require(len(keys) == len(data.keys), "所选群聊有重复")
    results = []
    # Like request preparation, this is a single transaction and has no network side effects.
    with DB.begin() as db:
        found, items, stamp = plan(db, data, u)
        require(stamp == data.snapshot, "群名单或申请状态已变化，请重新预览", 409)
        chosen = [r for r in items if r["key"] in keys and r["available"]]
        require(len(chosen) == len(keys), "所选群聊无效或已经被过滤", 409)
        for aid in data.targets:
            rows = [r for r in chosen if aid in r["available"]]
            if not rows:
                continue
            if data.channel == "qq":
                prepare_qq(db, found[aid], rows, data.verification, u.name)
            else:
                prepare_wechat(db, aid, rows)
            results.append({"id": aid, "count": len(rows)})
    for result in results:
        if data.channel == "qq":
            log(
                "review",
                f"跨账号导入群聊 · 登记 {result['count']} 条待提交",
                result["id"],
                actor=u.name,
            )
            hub.push("tickets", result["id"])
    if data.channel == "wechat":
        hub.push("wechat")
    return {"targets": results, "count": sum(r["count"] for r in results)}
