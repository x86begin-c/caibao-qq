"""Owner-only interactive utilities. Never expose a password or a database file over HTTP."""

import argparse
import getpass
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from cryptography.fernet import InvalidToken
from sqlalchemy import delete, select

from .auth import hasher
from .core import log, reveal
from .db import DATA, DB, Session, User, engine, now


def reset_admin(username):
    with DB() as db:
        user = db.scalar(select(User).filter_by(name=username, active=True, role="admin"))
    if not user:
        raise ValueError("没有找到启用中的管理员")
    password = getpass.getpass("请输入新密码（输入时不显示） ")
    if not 10 <= len(password.strip()) or len(password) > 128 or len(set(password)) < 5:
        raise ValueError("密码需要 10 至 128 位，至少包含 5 种不同字符")
    if password != getpass.getpass("请再次输入新密码 "):
        raise ValueError("两次输入不一致")
    digest = hasher.hash(password)
    with DB.begin() as db:
        row = db.get(User, user.id)
        if not row.active or row.role != "admin":
            raise ValueError("管理员权限已变更")
        row.digest = digest
        db.execute(delete(Session).where(Session.user_id == user.id))
    log("audit", f"重置管理员 {username} 的密码并撤销已有会话", actor="本机维护")
    print("密码已重置，请重新登录。")


def verify_db(conn):
    conn.execute("PRAGMA trusted_schema=OFF")
    if conn.execute("PRAGMA integrity_check").fetchone() != ("ok",):
        raise ValueError("数据库完整性检查失败")
    if conn.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("外键检查失败")
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    expected = {
        "users",
        "sessions",
        "accounts",
        "contacts",
        "tickets",
        "messages",
        "runs",
        "jobs",
        "templates",
        "knowledge",
        "events",
        "logs",
    }
    if not expected <= tables:
        raise ValueError("文件不是本版本的财宝数据库")
    if conn.execute("SELECT count(*) FROM users WHERE active=1 AND role='admin'").fetchone()[0] < 1:
        raise ValueError("备份没有可用的管理员")
    count = 0
    try:
        for token, ai, site in conn.execute("SELECT token,ai,site FROM accounts"):
            reveal(token)
            count += 1
            for config in (ai, site):
                cfg = json.loads(config)
                for k in ("api_key", "secret"):
                    reveal(cfg.get(k))
        for (flag,) in conn.execute("SELECT flag FROM tickets WHERE flag IS NOT NULL"):
            reveal(flag)
    except InvalidToken as e:
        raise ValueError("主密钥与备份不匹配，已终止操作") from e
    return count


def check_or_restore(path: Path, restore=False):
    if engine.dialect.name != "sqlite":
        raise ValueError("非 SQLite 数据库请使用数据库原生运维工具")
    original = Path(engine.url.database).resolve()
    path = path.resolve(strict=True)
    if original == path or (original.exists() and original.samefile(path)):
        raise ValueError("请选择独立备份文件")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as src:
        count = verify_db(src)
        print(f"备份校验通过，已核验 {count} 个账号的凭据。")
        if not restore:
            return
        engine.dispose()
        # Stage a complete, inert database on disk. Preserve the source and the old database.
        staged = DATA / (".restore-" + uuid4().hex + ".tmp")
        try:
            with closing(sqlite3.connect(staged)) as tmp:
                src.backup(tmp)
                tmp.execute("PRAGMA trusted_schema=OFF")
                with tmp:
                    tmp.execute("DELETE FROM sessions")
                    tmp.execute("UPDATE accounts SET enabled=0, online=0")
                    tmp.execute(
                        "UPDATE jobs SET state='paused', detail='从备份恢复，请核对发送记录' WHERE state='active'"
                    )
                    tmp.execute(
                        "INSERT INTO logs(created,area,level,actor,body) VALUES(?,?,?,?,?)",
                        (
                            now(),
                            "audit",
                            "warning",
                            "本机维护",
                            "从备份恢复，已停用接入、暂停任务并撤销全部会话",
                        ),
                    )
                verify_db(tmp)
                with closing(sqlite3.connect(original)) as dest:
                    if dest.execute(
                        "SELECT count(*) FROM sqlite_master WHERE type='table'"
                    ).fetchone()[0]:
                        folder = DATA / "backups"
                        folder.mkdir(mode=0o700, exist_ok=True)
                        rescue = folder / f"before-restore-{now()}-{uuid4().hex[:8]}.db"
                        with closing(sqlite3.connect(rescue)) as safe:
                            dest.backup(safe)
                        print(f"恢复前副本已保存到 {rescue}，请单独保管。")
                    tmp.backup(dest)
        finally:
            staged.unlink(missing_ok=True)
    print("已恢复。重新启动后，请核对备份日期之后的退订名单和发送记录，再启用连接和任务。")


def main():
    parser = argparse.ArgumentParser(description="财宝本机维护工具")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("reset-admin", help="重置本机管理员密码并撤销已有会话").add_argument(
        "username"
    )
    for name in ("verify", "restore"):
        command = actions.add_parser(name)
        command.add_argument("backup", type=Path)
        if name == "restore":
            command.add_argument(
                "--stopped",
                action="store_true",
                required=True,
                help="确认已停止所有应用进程，并使用指定备份替换当前数据",
            )
    args = parser.parse_args()
    try:
        if args.action == "reset-admin":
            reset_admin(args.username)
        else:
            check_or_restore(args.backup, args.action == "restore")
    except (ValueError, OSError, sqlite3.Error) as e:
        parser.exit(1, f"维护失败 · {e}\n")


if __name__ == "__main__":
    main()
