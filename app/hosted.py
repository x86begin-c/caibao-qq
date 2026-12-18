"""Opt-in personal QQ services, isolated per server-side QQ instance."""

import os
import re
import secrets
from pathlib import Path

ROOT = Path("/run/caibao")
MAX_SLOTS = 3
PRIVATE_REVERSE = "ws://console:3000"
ADDRESSES = tuple(f"http://qq{i}:6099" for i in range(1, MAX_SLOTS + 1))


def endpoints() -> tuple[str, ...]:
    count = os.getenv("CAIBAO_QQ_COUNT", "0")
    if count not in {str(i) for i in range(MAX_SLOTS + 1)}:
        raise RuntimeError("CAIBAO_QQ_COUNT 应为 0 至 3 的整数")
    return ADDRESSES[: int(count)]


def _path(slot):
    return ROOT / f"qq{slot}" / "webui-key"


def access(slot):
    """Read only the private file created by this deployment, never an existing QQ profile."""
    key = _path(slot)
    if not key.is_file() or key.is_symlink() or key.stat().st_size != 64:
        raise RuntimeError("服务器 QQ 配对文件损坏，请恢复该实例的密钥卷")
    value = key.read_bytes()
    if not re.fullmatch(rb"[a-f0-9]{64}", value):
        raise RuntimeError("服务器 QQ 配对密钥无效，请从备份恢复")
    return value.decode("ascii")


def initialize():
    """Generate independent keys once. Each QQ container sees just its own read-only volume."""
    for slot, _ in enumerate(endpoints(), 1):
        key = _path(slot)
        if not key.parent.is_dir():
            raise RuntimeError("未挂载服务器 QQ 配对卷，请使用配套的 compose.qq.yaml 启动")
        if not key.exists():
            tmp = key.with_name(".new-" + secrets.token_hex(8))
            try:
                with os.fdopen(
                    os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
                ) as fp:
                    fp.write(secrets.token_hex(32).encode("ascii"))
                    fp.flush()
                    os.fsync(fp.fileno())
                try:
                    os.link(tmp, key)
                except FileExistsError:
                    pass
            finally:
                tmp.unlink(missing_ok=True)
        access(slot)
