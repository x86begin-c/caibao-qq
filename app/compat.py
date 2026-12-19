"""Read existing installations without renaming a live SQLite database or its WAL."""

import os
from pathlib import Path

PREVIOUS_NAME = "yunqiao"
DATABASE = "caibao.db"
PREVIOUS_DATABASE = PREVIOUS_NAME + ".db"


def local_database(folder: Path) -> Path:
    current = folder / DATABASE
    prior = folder / PREVIOUS_DATABASE
    if current.exists() and prior.exists():
        raise RuntimeError("检测到新旧两份数据库，请先备份并用 DATABASE_URL 指定要使用的文件")
    return prior if prior.exists() else current


def master_key_setting() -> str | None:
    current = os.getenv("CAIBAO_KEY")
    prior = os.getenv("YUNQIAO_KEY")
    if current and prior and current != prior:
        raise RuntimeError("新旧主密钥设置不一致，请核对原有密钥后仅保留 CAIBAO_KEY")
    return current or prior
