"""Small synchronous transactions. Never hold a transaction while talking to a bot."""

import json
import os
import re
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Column,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    inspect,
    text,
)
from sqlalchemy.orm import declarative_base, sessionmaker

from .compat import PREVIOUS_NAME, local_database

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.getenv("DATA_DIR", ROOT / "data")).resolve()
DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
TZ = ZoneInfo("Asia/Shanghai")
DB_URL = os.getenv("DATABASE_URL") or f"sqlite:///{local_database(DATA).as_posix()}"
engine = create_engine(
    DB_URL, pool_pre_ping=True, json_serializer=lambda value: json.dumps(value, ensure_ascii=False)
)
if engine.dialect.name == "sqlite":

    @event.listens_for(engine, "connect")
    def configure(dbapi, _):
        dbapi.execute("PRAGMA journal_mode=WAL")
        dbapi.execute("PRAGMA busy_timeout=6000")
        dbapi.execute("PRAGMA foreign_keys=ON")


DB = sessionmaker(engine, expire_on_commit=False)
Base = declarative_base()


def now():
    return int(time.time())


def today():
    return int(datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


class Row(Base):
    __abstract__ = True
    id = Column(Integer, primary_key=True)
    created = Column(BigInteger, nullable=False, default=now, index=True)

    def fields(self, *hidden):
        return {
            col.key: getattr(self, col.key)
            for col in self.__table__.columns
            if col.key not in hidden
        }


class User(Row):
    __tablename__ = "users"
    name = Column(String(64), unique=True, nullable=False)
    digest = Column(Text, nullable=False)
    role = Column(String(16), nullable=False)
    active = Column(Boolean, default=True)


class Session(Row):
    __tablename__ = "sessions"
    token = Column(String(64), unique=True, nullable=False)
    user_id = Column(ForeignKey("users.id"), nullable=False)
    device = Column(String(64), default="")
    expires = Column(BigInteger, index=True, nullable=False)


class Account(Row):
    __tablename__ = "accounts"
    qq = Column(String(20), unique=True, nullable=False)
    label = Column(String(80), default="")
    category = Column(String(48), default="", server_default="", nullable=False)
    nickname = Column(Text, default="")
    login_url = Column(Text, default="")
    token = Column(Text, nullable=False)
    enabled = Column(Boolean, default=True)
    online = Column(Boolean, default=False)
    seen = Column(BigInteger)
    version = Column(Text, default="")
    policy = Column(JSON, default=dict)
    ai = Column(JSON, default=dict)
    site = Column(JSON, default=dict)


class WeChatSpace(Row):
    """One administrator's address book, bound only after a local identity check."""

    __tablename__ = "wechat_spaces"
    owner = Column(ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(60), nullable=False)
    category = Column(String(48), default="", nullable=False)
    identity = Column(String(64), nullable=False, default="")
    salt = Column(String(48), nullable=False)
    synced_friends = Column(BigInteger, default=0)
    synced_groups = Column(BigInteger, default=0)


class WeChatContact(Row):
    __tablename__ = "wechat_contacts"
    __table_args__ = (UniqueConstraint("space", "kind", "name"),)
    space = Column(ForeignKey("wechat_spaces.id"), nullable=False, index=True)
    kind = Column(String(12), nullable=False)
    name = Column(String(128), nullable=False)
    alias = Column(String(100), nullable=False, default="")
    category = Column(String(80), nullable=False, default="")
    tags = Column(JSON, nullable=False, default=list)
    notes = Column(Text, nullable=False, default="")
    stage = Column(String(16), nullable=False, default="lead")
    consent = Column(String(16), nullable=False, default="unknown")
    proof = Column(Text, nullable=False, default="")
    follow_at = Column(BigInteger, nullable=False, default=0)
    pinned = Column(Boolean, nullable=False, default=False)
    starred = Column(Boolean, nullable=False, default=False)
    muted = Column(Boolean, nullable=False, default=False)
    checked = Column(BigInteger, nullable=False, default=0)
    ambiguous = Column(Boolean, nullable=False, default=False)


class WeChatTask(Row):
    """Only never-dispatched items can return to waiting."""

    __tablename__ = "wechat_tasks"
    space = Column(ForeignKey("wechat_spaces.id"), nullable=False, index=True)
    state = Column(String(16), nullable=False, index=True)
    action = Column(String(16), nullable=False)
    request_key = Column(String(64), nullable=False, unique=True)
    body = Column(Text, nullable=False)
    rows = Column(JSON, nullable=False)
    next_at = Column(BigInteger, nullable=False, index=True)
    interval = Column(Integer, nullable=False)
    detail = Column(String(200), nullable=False, default="")


class ConversationFlag(Base):
    """Console preferences belong to the current reader, never to a QQ bot."""

    __tablename__ = "conversation_flags"
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    account = Column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    kind = Column(String(16), primary_key=True)
    target = Column(String(20), primary_key=True)
    pinned = Column(Boolean, nullable=False, default=False)
    starred = Column(Boolean, nullable=False, default=False)
    muted = Column(Boolean, nullable=False, default=False)


class NapCatBinding(Base):
    """A local QQ client identified by the administrator before pairing its OneBot link."""

    __tablename__ = "napcat_bindings"
    account = Column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    endpoint = Column(String(64), nullable=False)
    qq_version = Column(String(96), nullable=False)
    configured = Column(Boolean, nullable=False, default=False)


class IcalinguaBinding(Base):
    """Each local worker owns one isolated profile. Never accept a WS for this account."""

    __tablename__ = "icalingua_bindings"
    account = Column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    profile = Column(String(32), nullable=False, unique=True)
    # Fingerprints allow recovery of our own stale NapCat row after switching back.
    former_endpoint = Column(String(64), nullable=False, default="")
    former_digest = Column(String(64), nullable=False, default="")


class RequestAttempt(Base):
    """A committed claim prevents replay, even after an interrupted write or restart."""

    __tablename__ = "request_attempts"
    __table_args__ = (Index("ix_request_attempt_account_time", "account", "created"),)
    ticket = Column(ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True)
    account = Column(ForeignKey("accounts.id"), nullable=False)
    kind = Column(String(24), nullable=False)
    target = Column(String(20), nullable=False)
    actor = Column(String(64), nullable=False)
    created = Column(BigInteger, nullable=False, default=now)
    outcome = Column(String(16), nullable=False, default="sending")
    # Nonzero only for a numeric QQ rejection 170 returned by an actual write.
    cooldown_until = Column(BigInteger, nullable=False, default=0, server_default="0")


class MemberRequirement(Base):
    """Keep the original selection criteria even if a draft is submitted later."""

    __tablename__ = "member_requirements"
    ticket = Column(ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True)
    exclude_managers = Column(Boolean, nullable=False)
    min_qq_level = Column(Integer, nullable=False)


class FriendTask(Row):
    """One operator-confirmed list. Timing is relative to the last result."""

    __tablename__ = "friend_tasks"
    account = Column(ForeignKey("accounts.id"), nullable=False, index=True)
    author = Column(ForeignKey("users.id"), nullable=False)
    actor = Column(String(64), nullable=False)
    qq = Column(String(20), nullable=False)
    protocol = Column(String(16), nullable=False)
    minimum = Column(Integer, nullable=False)
    maximum = Column(Integer, nullable=False)
    on_170 = Column(String(8), nullable=False, default="wait", server_default="wait")
    hits_170 = Column(Integer, nullable=False, default=0, server_default="0")
    state = Column(String(16), nullable=False, index=True, default="active")
    next_at = Column(BigInteger, default=0, nullable=False)
    detail = Column(Text, default="", nullable=False)


class FriendTaskItem(Row):
    __tablename__ = "friend_task_items"
    __table_args__ = (
        Index("ix_friend_task_order", "task", "state", "id"),
        Index(
            "uq_friend_task_reservation",
            "ticket",
            unique=True,
            sqlite_where=text("state IN ('waiting', 'running')"),
            postgresql_where=text("state IN ('waiting', 'running')"),
        ),
    )
    task = Column(ForeignKey("friend_tasks.id"), nullable=False)
    ticket = Column(ForeignKey("tickets.id"), nullable=False, index=True)
    signature = Column(String(64), nullable=False)
    state = Column(String(16), nullable=False, default="waiting")
    reason = Column(Text, nullable=False, default="")

    @classmethod
    def reserved(cls):
        return cls.state.in_(("waiting", "running"))


class GroupCreation(Row):
    """A durable one-shot claim. Never store client IDs or a list of invitees."""

    __tablename__ = "group_creations"
    account = Column(ForeignKey("accounts.id"), nullable=False, index=True)
    operation = Column(String(32), unique=True, nullable=False)
    signature = Column(String(64), nullable=False)
    actor = Column(String(64), nullable=False)
    count = Column(Integer, nullable=False)
    state = Column(String(16), nullable=False, default="uncertain")
    group = Column(String(20), default="")


class NapCatAccess(Base):
    """Optional encrypted WebUI access, scoped to an operator-configured endpoint."""

    __tablename__ = "napcat_access"
    endpoint = Column(String(64), primary_key=True)
    secret = Column(Text, nullable=False)


class Contact(Row):
    __tablename__ = "contacts"
    __table_args__ = (UniqueConstraint("account", "kind", "qq"),)
    account = Column(ForeignKey("accounts.id"), nullable=False, index=True)
    kind = Column(String(16), nullable=False)
    qq = Column(String(20), nullable=False)
    name = Column(Text, default="")
    alias = Column(Text, default="")
    listed = Column(Boolean, default=False)
    joined = Column(BigInteger, index=True)
    members = Column(Integer, default=0)
    category = Column(Text, default="")
    tags = Column(JSON, default=list)
    consent = Column(String(16), default="unknown")
    proof = Column(Text, default="")
    consent_at = Column(BigInteger)
    source = Column(Text, default="QQ")
    stage = Column(String(16), default="lead")
    won_at = Column(BigInteger, index=True)
    notes = Column(Text, default="")
    policy = Column(JSON, default=dict)


class MessageRead(Base):
    """One independent console read position per operator and QQ account."""

    __tablename__ = "message_reads"
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    account = Column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    last_id = Column(Integer, nullable=False)


class ConversationRead(Base):
    """A per-operator, per-peer cursor in addition to the existing account cursor."""

    __tablename__ = "conversation_reads"
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    account = Column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    kind = Column(String(16), primary_key=True)
    target = Column(String(20), primary_key=True)
    last_id = Column(Integer, nullable=False)


class Message(Row):
    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_chat", "account", "kind", "target", "created"),
        Index("ix_messages_unread", "account", "direction", "id"),
        Index("ix_conversation_id", "account", "kind", "target", "id"),
    )
    account = Column(ForeignKey("accounts.id"), nullable=False)
    kind = Column(String(16), nullable=False)
    target = Column(String(20), nullable=False)
    sender = Column(String(20), default="")
    member = Column(String(20), default="")
    thread_qq = Column(String(20), default="")
    name = Column(Text, default="")
    direction = Column(String(8), nullable=False)
    body = Column(Text, default="")
    image = Column(Boolean, default=False)
    source = Column(String(32), nullable=False)
    status = Column(String(16), nullable=False)
    detail = Column(Text, default="")
    remote_id = Column(String(80))
    fingerprint = Column(String(64), index=True)
    key = Column(String(128), unique=True)
    run_id = Column(ForeignKey("runs.id"), index=True)


class Ticket(Row):
    __tablename__ = "tickets"
    account = Column(ForeignKey("accounts.id"), index=True, nullable=False)
    kind = Column(String(24), nullable=False, index=True)
    qq = Column(String(20), default="")
    group = Column(String(20), default="")
    body = Column(Text, default="")
    flag = Column(Text)
    subtype = Column(String(20), default="")
    status = Column(String(16), default="pending", index=True)
    result = Column(Text, default="")
    due = Column(BigInteger)
    handled = Column(BigInteger)
    actor = Column(Text, default="")
    run_id = Column(ForeignKey("runs.id"))


class Template(Row):
    __tablename__ = "templates"
    name = Column(Text, nullable=False)
    kind = Column(String(24), nullable=False)
    body = Column(Text, default="")
    image = Column(Text, default="")


class Knowledge(Row):
    __tablename__ = "knowledge"
    account = Column(ForeignKey("accounts.id"), index=True)
    title = Column(Text, nullable=False)
    content = Column(Text, nullable=False)
    category = Column(Text, default="通用")
    active = Column(Boolean, default=True)


class Job(Row):
    __tablename__ = "jobs"
    account = Column(ForeignKey("accounts.id"), nullable=False, index=True)
    kind = Column(String(16), nullable=False)
    name = Column(Text, nullable=False)
    trigger = Column(String(32), nullable=False)
    schedule = Column(JSON, default=dict)
    payload = Column(JSON, default=dict)
    next_at = Column(BigInteger, index=True)
    state = Column(String(16), default="active")
    errors = Column(Integer, default=0)
    detail = Column(Text, default="")


class Run(Row):
    __tablename__ = "runs"
    job_id = Column(ForeignKey("jobs.id"), index=True, nullable=False)
    key = Column(String(160), unique=True, nullable=False)
    state = Column(String(16), default="running")
    trace = Column(JSON, default=list)
    cursor = Column(JSON, default=dict)
    finished = Column(BigInteger)
    success = Column(Integer, default=0)
    failed = Column(Integer, default=0)


class Event(Row):
    __tablename__ = "events"
    key = Column(String(128), unique=True, nullable=False)


class Log(Row):
    __tablename__ = "logs"
    account = Column(ForeignKey("accounts.id"), index=True)
    level = Column(String(16), default="info")
    area = Column(String(24), index=True)
    actor = Column(Text, default="系统")
    body = Column(Text)


def initialize_schema():
    """Create new databases and upgrade the early single-folder development schema in place."""
    Base.metadata.create_all(engine)
    additions = (
        ("accounts", "category", "VARCHAR(48) NOT NULL DEFAULT ''"),
        ("messages", "thread_qq", "VARCHAR(20) DEFAULT ''"),
        ("sessions", "device", "VARCHAR(64) DEFAULT ''"),
        ("request_attempts", "cooldown_until", "BIGINT NOT NULL DEFAULT 0"),
        ("friend_tasks", "on_170", "VARCHAR(8) NOT NULL DEFAULT 'wait'"),
        ("friend_tasks", "hits_170", "INTEGER NOT NULL DEFAULT 0"),
    )
    with engine.begin() as conn:
        # create_all skips additional indexes on pre-existing tables.
        for model in (Message, Contact):
            for index in model.__table__.indexes:
                if index.name in {"ix_messages_unread", "ix_conversation_id", "ix_contacts_joined"}:
                    index.create(conn, checkfirst=True)
        inspector = inspect(conn)
        for table, column, datatype in additions:
            if column not in {c["name"] for c in inspector.get_columns(table)}:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {datatype}"))


def confirm_friends(db, aid, qq=None):
    """Close add-friend tickets only on authoritative friend lists or friend_add events."""
    from sqlalchemy import select, update

    listed = select(Contact.qq).filter_by(account=aid, kind="user", listed=True)
    if qq is not None:
        listed = listed.where(Contact.qq == qq)
    return db.execute(
        update(Ticket)
        .where(
            Ticket.account == aid,
            Ticket.kind == "add_friend",
            Ticket.status == "pending",
            Ticket.qq.in_(listed),
        )
        .values(
            status="approved",
            actor="系统",
            handled=now(),
            result="好友新增通知已确认" if qq else "好友列表已核验",
        )
    ).rowcount


def close_contact_requests(db, aid, qq):
    from sqlalchemy import update

    return db.execute(
        update(Ticket)
        .where(
            Ticket.account == aid,
            Ticket.kind.in_(("add_friend", "invite")),
            Ticket.status == "pending",
            Ticket.qq == qq,
        )
        .values(status="rejected", actor="系统", handled=now(), result="客户已拒绝联系或退订")
    ).rowcount


def confirm_groups(db, aid, group=None):
    """Only QQ membership data can close an outgoing group application as joined."""
    from sqlalchemy import select, update

    joined = select(Contact.qq).filter_by(account=aid, kind="group", listed=True)
    if group:
        joined = joined.where(Contact.qq == group)
    return db.execute(
        update(Ticket)
        .where(
            Ticket.account == aid,
            Ticket.kind == "join_group",
            Ticket.status == "pending",
            Ticket.group.in_(joined),
        )
        .values(
            status="approved",
            actor="系统",
            handled=now(),
            result="入群通知已确认" if group else "群列表已核验",
        )
    ).rowcount


def backup_files():
    # The embedded date, not the brand prefix, determines retention after an upgrade.
    pattern = re.compile(rf"(?:caibao|{PREVIOUS_NAME})-\d{{8}}-\d{{6}}-\d{{6}}\.db")
    files = (
        file
        for file in (DATA / "backups").glob("*.db")
        if pattern.fullmatch(file.name) and file.is_file() and not file.is_symlink()
    )
    return sorted(files, key=lambda file: file.name.partition("-")[2], reverse=True)


def backup():
    if engine.dialect.name != "sqlite":
        raise ValueError("请通过 PostgreSQL 自身工具备份")
    path = DATA / "backups"
    path.mkdir(mode=0o700, exist_ok=True)
    output = path / datetime.now(TZ).strftime("caibao-%Y%m%d-%H%M%S-%f.db")
    temp = output.with_suffix(".part")
    src = sqlite3.connect(engine.url.database)
    dest = sqlite3.connect(temp)
    try:
        src.backup(dest, pages=256)
        if dest.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("备份完整性检查失败")
    finally:
        dest.close()
        src.close()
    temp.replace(output)
    for old in backup_files()[14:]:
        old.unlink(missing_ok=True)
    return output.name
