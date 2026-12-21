"""Install pinned pywechat dependencies for the embedded Windows interpreter.

Optional, per-user, and independent of the console's Python and QQ runtime.
Never runs setup.py, pip, .pth scripts or shell commands from a package.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

LOCK = Path(__file__).with_name("wechat-windows.lock.json")
_handles = []


def destination(root, name):
    parts = name.split("/")
    if not name or any(
        p in {"", ".", ".."}
        or p.endswith((" ", "."))
        or "\\" in p
        or ":" in p
        or re.fullmatch(r"(aux|nul|prn|con|com[1-9]|lpt[1-9])(?:\..*)?", p, re.I)
        for p in parts
    ):
        raise ValueError("非法组件文件名")
    target = root.joinpath(*parts)
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError("组件路径越界")
    return target


def fetch(entry):
    url = entry["url"]
    size = entry["size"]
    name = entry["name"]
    if (
        not url.startswith("https://files.pythonhosted.org/packages/")
        or not url.endswith("/" + name)
        or not re.fullmatch(r"[\w.-]+", name)
        or not 1 <= size <= 40_000_000
    ):
        raise ValueError("未知组件来源")
    with urllib.request.urlopen(url, timeout=100) as r:
        if urlsplit(r.url).netloc != "files.pythonhosted.org" or urlsplit(r.url).scheme != "https":
            raise ValueError("未知下载地址")
        return r.read(size + 1)


def install(root, entry, blob):
    if len(blob) != entry["size"] or hashlib.sha256(blob).hexdigest() != entry["sha256"]:
        raise ValueError("组件校验失败")

    def save(path, data):
        file = destination(root, path)
        file.parent.mkdir(exist_ok=True, parents=True)
        with file.open("xb") as f:
            f.write(data)

    if entry["name"].endswith(".whl"):
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            for item in z.infolist():
                name = item.filename
                if item.is_dir() or ".data/" in name or name.endswith((".pyc", ".pth")):
                    continue
                save(name, z.read(item))
        return
    # These six small pure-Python projects distribute only source archives.
    source = entry["source"]
    package = source.split("/")[-1]
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        for item in tar:
            if item.isfile() and item.name.startswith(source + "/") and item.name.endswith(".py"):
                save(package + item.name[len(source) :], tar.extractfile(item).read())
    if not (root / package / "__init__.py").is_file():
        raise ValueError("未找到组件入口")


def provision(home, download=fetch):
    lock = LOCK.read_bytes()
    stamp = hashlib.sha256(lock).hexdigest()[:20]
    home.mkdir(parents=True, exist_ok=True)
    folder = home / ("engine-" + stamp)
    if folder.exists():
        if (
            not (folder / "complete").is_file()
            or folder.is_symlink()
            or folder.resolve().parent != home.resolve()
        ):
            raise ValueError("微信组件目录异常")
        return folder
    with tempfile.TemporaryDirectory(dir=home, prefix="wechat-") as work:
        build = Path(work) / "packages"
        build.mkdir()
        entries = json.loads(lock)
        with ThreadPoolExecutor(max_workers=4) as pool:
            for item, data in zip(entries, pool.map(download, entries), strict=True):
                install(build, item, data)
        (build / "complete").write_text(stamp, encoding="ascii")
        build.rename(folder)
    return folder


def activate(root):
    if sys.platform != "win32" or sys.version_info[:2] != (3, 14) or sys.maxsize < 2**32:
        raise RuntimeError("请使用财宝 Windows x64 完整包内的运行环境")
    # pywin32 normally loads these locations using a .pth file. The portable
    # interpreter intentionally disables site initialization.
    sys.dont_write_bytecode = True
    _handles.append(os.add_dll_directory(str(root / "pywin32_system32")))
    sys.path[:0] = [
        str(root / p) for p in ("", "win32", "win32/lib", "Pythonwin", "pywin32_system32")
    ]
    import pywin32_bootstrap  # noqa: F401


def setup():
    base = Path(os.environ["LOCALAPPDATA"]) / "Caibao" / "wechat"
    activate(provision(base))
