"""Opt-in personal QQ services, isolated per server-side QQ instance."""

import os
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

ROOT = Path("/run/caibao")
MAX_SLOTS = 3
PRIVATE_REVERSE = "ws://console:3000"
ADDRESSES = tuple(f"http://qq{i}:6099" for i in range(1, MAX_SLOTS + 1))
WINDOWS_PORTS = (16609, 16610, 16611)
WINDOWS_ADDRESSES = tuple(f"http://127.0.0.1:{port}" for port in WINDOWS_PORTS)


class GroupConnection(Protocol):
    async def request(self, action, packet, verify, timeout) -> dict: ...


class NativeSetup(Protocol):
    setup_state: str
    setup_progress: int | None
    setup_download: dict[str, int] | None

    def request_setup(self) -> None: ...


@dataclass(frozen=True)
class Windows:
    """Only set by the native Windows launcher. Never accepts a URL from the browser."""

    root: Path
    count: int
    port: int
    issue: Callable[[int], str]
    needs_install: bool = False
    username: str = ""
    component: str = ""
    setup: NativeSetup | None = None
    groups: dict[int, GroupConnection] | None = None


desktop: Windows | None = None


def endpoints() -> tuple[str, ...]:
    if desktop:
        if not 1 <= desktop.count <= MAX_SLOTS:
            raise RuntimeError("Windows 模式支持 1 至 3 个 QQ 账号")
        return WINDOWS_ADDRESSES[: desktop.count]
    count = os.getenv("CAIBAO_QQ_COUNT", "0")
    if count not in {str(i) for i in range(MAX_SLOTS + 1)}:
        raise RuntimeError("CAIBAO_QQ_COUNT 应为 0 至 3 的整数")
    return ADDRESSES[: int(count)]


def _path(slot):
    return (desktop.root if desktop else ROOT) / f"qq{slot}" / "webui-key"


def request_start(base: str) -> None:
    """Wake only the selected managed Linux slot, after the admin request is validated."""
    if desktop or os.getenv("CAIBAO_QQ_ON_DEMAND") != "1":
        return
    slots = endpoints()
    if base not in slots:
        return
    marker = _path(slots.index(base) + 1).with_name("start-requested")
    try:
        with marker.open("xb"):
            pass
    except FileExistsError:
        if marker.is_symlink() or not marker.is_file() or marker.stat().st_size:
            raise RuntimeError("服务器 QQ 启动标记异常，请检查配对卷") from None


def reverse():
    if desktop:
        return f"ws://127.0.0.1:{desktop.port}"
    return PRIVATE_REVERSE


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
        if desktop:
            key.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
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
                    if desktop and os.name == "nt":
                        # NT rename fails if the destination exists, including on exFAT.
                        tmp.rename(key)
                    else:
                        os.link(tmp, key)
                except FileExistsError:
                    pass
            finally:
                tmp.unlink(missing_ok=True)
        access(slot)
