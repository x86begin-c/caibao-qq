"""Runtime primitives shared by API, schedulers and transports."""

import asyncio
import hashlib
import os
from pathlib import Path
from weakref import WeakValueDictionary

from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .compat import master_key_setting
from .db import DATA, DB, Account, Contact, Event, Log, Session, User, engine, now


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def stored(filename, create):
    file = DATA / filename
    if not file.exists():
        with os.fdopen(os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(create())
    return file.read_text().strip()


def key():
    env = master_key_setting()
    db_path = (
        Path(engine.url.database)
        if engine.dialect.name == "sqlite" and engine.url.database
        else None
    )
    if (
        not env
        and not (DATA / "master.key").exists()
        and db_path is not None
        and db_path.is_file()
        and db_path.stat().st_size
    ):
        raise RuntimeError("已有数据库缺少主密钥，请先恢复 data/master.key 或指定 CAIBAO_KEY")
    return Fernet(env or stored("master.key", lambda: Fernet.generate_key().decode()))


cipher = key()


def seal(value):
    return cipher.encrypt(value.encode()).decode() if value else ""


def reveal(value):
    return cipher.decrypt(value.encode()).decode() if value else ""


def require(condition, msg, status=400):
    if not condition:
        raise HTTPException(status, msg)


def one(db, model, entity_id):
    obj = db.get(model, entity_id)
    require(obj is not None, "记录不存在", 404)
    return obj


def account(aid):
    with DB() as db:
        return one(db, Account, aid)


def contact(db, aid, kind, qq, ensure=False, **values):
    c = db.scalar(select(Contact).filter_by(account=aid, kind=kind, qq=str(qq)))
    if c is None and ensure:
        c = Contact(account=aid, kind=kind, qq=str(qq), **values)
        db.add(c)
        db.flush()
    return c


def unique_event(value):
    try:
        with DB.begin() as db:
            db.add(Event(key=digest(value)))
        return True
    except IntegrityError:
        return False


def identity(token):
    if not token:
        return None
    with DB() as db:
        return db.scalar(
            select(User)
            .join(Session)
            .where(
                Session.token == digest(token),
                Session.expires > now(),
                User.active.is_(True),
            )
        )


def public_account(a, admin=False):
    values = a.fields("token", "ai", "site", "login_url")
    values.update(ai_enabled=bool(a.ai.get("enabled")), site_ready=bool(a.site.get("urls")))
    if admin:
        values.update(login_url=a.login_url)
        for k in ("ai", "site"):
            values[k] = {**getattr(a, k)}
            for field in ("api_key", "secret"):
                values[k]["has_" + field] = bool(values[k].pop(field, None))
    return values


class Hub:
    def __init__(self):
        self.queues = set()
        self.tasks = set()
        self.locks = WeakValueDictionary()
        self.scheduler = None
        self.started = now()

    def lock(self, *key):
        # A waiting context keeps the lock alive. Completed customer sessions need no cache.
        return self.locks.setdefault(key, asyncio.Lock())

    def push(self, topic, aid=None, **extra):
        for q in list(self.queues):
            if not q.full():
                q.put_nowait({"topic": topic, "account": aid, "ts": now(), **extra})

    def spawn(self, coro):
        task = asyncio.create_task(coro)
        self.tasks.add(task)

        def done(t):
            self.tasks.discard(t)
            if not t.cancelled() and t.exception():
                log("system", error_text(t.exception()), level="error")

        task.add_done_callback(done)
        return task

    async def stop(self):
        for t in list(self.tasks):
            t.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        self.locks.clear()


hub = Hub()


def log(area, body, aid=None, level="info", actor="系统", *, notify=True):
    with DB.begin() as db:
        db.add(Log(area=area, account=aid, body=str(body)[:1000], level=level, actor=actor))
    hub.push("logs", aid)
    if notify and area in {"connection", "job", "system"} and level in {"warning", "error"}:
        hub.push("alert", aid, area=area, level=level, message=str(body)[:150])


class Problem(Exception):
    """Safe diagnostic that does not include request secrets or raw remote responses."""


def error_text(error):
    if isinstance(error, HTTPException):
        return str(error.detail)[:300]
    if isinstance(error, Problem):
        return str(error)[:300]
    if isinstance(error, TimeoutError):
        return "等待回执超时，请人工核实"
    return "处理失败 (" + type(error).__name__ + ")"


def terms(s):
    import re

    return [w.strip().casefold() for w in re.split("[,，、\n]", s or "") if w.strip()]


def matches(rules, value):
    return any(w in value.casefold() for w in terms(rules))


class JobStopped(Problem):
    """Operator changed the job while this process was waiting for I/O."""
