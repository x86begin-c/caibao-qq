"""Build a private, offline Windows package without enumerating the user's data."""

import hashlib
import json
import os
import re
import stat
import tempfile
import zipfile
from pathlib import Path

from scripts import windows_qq as qq
from scripts import windows_runtime as kit
from scripts import windows_sources as sources

MANIFEST = "runtime/caibao-files.json"
PUBLIC_ARTIFACTS = {"runtime/python314.zip", "runtime/packages/certifi/cacert.pem"}


def clean_whale(root, store):
    """Only the known, unchanged Whale program can be packed from a live installation."""
    candidates = [
        sources.local_whale(root),
        store / ("program-" + sources.WHALE.program),
        kit.discover(root),
    ]
    for source in candidates:
        if source and source.is_dir() and not kit.linked(source):
            try:
                if kit.fingerprint(source) == sources.WHALE.program:
                    return source
            except (OSError, kit.RuntimeIssue):
                continue
    return None


def inventory(root):
    target = root / MANIFEST
    if not target.is_file() or kit.linked(target) or target.stat().st_size > 3000000:
        raise kit.RuntimeIssue("请在已完整解压的财宝 Windows 运行包内制作离线包。")
    data = target.read_bytes()
    try:
        meta = json.loads(data)
        version = meta["version"]
        entries = meta["files"]
        if not (
            isinstance(version, str)
            and re.fullmatch(r"\d+\.\d+\.\d+", version)
            and isinstance(entries, dict)
            and {"启动财宝.cmd", "runtime/python.exe", "web/dist/index.html"} <= set(entries)
        ):
            raise ValueError()
    except (ValueError, KeyError, TypeError):
        raise kit.RuntimeIssue("财宝文件清单异常，请重新解压 Windows 运行包。") from None
    for name, sha in entries.items():
        parts = kit.parts(name)
        if (
            name != "/".join(parts)
            or parts[0].lower() in {"data", "profiles", "backups", sources.PACKAGES}
            or any(i.startswith(".env") and i != ".env.example" for i in parts)
            or (
                name not in PUBLIC_ARTIFACTS
                and name.lower().endswith(
                    (
                        ".key",
                        ".db",
                        ".pem",
                        ".sqlite",
                        ".log",
                        ".zip",
                        ".db-wal",
                        ".db-shm",
                        ".pfx",
                        ".sqlite3",
                    )
                )
            )
            or parts[-1].casefold() in {"webui.json", "onebot11.json", "setup-code", "master.key"}
            or parts[-1].casefold().startswith("onebot11_")
            or name == MANIFEST
            or not isinstance(sha, str)
            or not re.fullmatch("[0-9a-f]{64}", sha)
        ):
            raise kit.RuntimeIssue("文件清单包含意外内容，已停止打包。")
    return version, entries, data


def record(name, *, compressed=True):
    item = zipfile.ZipInfo(name)
    item.create_system = 3
    item.external_attr = (stat.S_IFREG | 0o644) << 16
    if compressed:
        item.compress_type = zipfile.ZIP_DEFLATED
    return item


def copy_verified(z, dest, path, expected=None, *, compressed=True):
    if not path.is_file() or kit.linked(path):
        raise kit.RuntimeIssue("运行包含链接或缺少文件，请重新解压。")
    digest = hashlib.sha256()
    with path.open("rb") as src, z.open(record(dest, compressed=compressed), "w") as out:
        while block := src.read(1024**2):
            digest.update(block)
            out.write(block)
    if expected is not None and digest.hexdigest() != expected:
        raise kit.RuntimeIssue("打包时发现程序文件已变化，请重新核对。")
    return digest.digest()


def copy_local_whale(z, prefix, folder):
    # The approved program digest identifies the complete selected set and all contents.
    # No additional DLL, modified JS or private configuration can pass this check.
    digest = hashlib.sha256()
    files = sorted("/".join(parts) for parts, _, _ in kit.folder_files(folder))
    for name in files:
        digest.update(name.encode("utf-8") + b"\0")
        digest.update(copy_verified(z, prefix + sources.LOCAL + "/" + name, folder / name))
    if digest.hexdigest() != sources.WHALE.program:
        raise kit.RuntimeIssue("小鲸鱼目录有变化，未生成离线包。")


def build(root: Path, store: Path, directory: Path, *, with_community=True, online=False):
    """Copy only recorded release files and approved packages. Never include profiles."""
    version, entries, manifest = inventory(root)
    directory.mkdir(parents=True, exist_ok=True)
    name = f"caibao-{version}-windows-x64-qq"
    if not with_community:
        name += "-whale"
    output = directory / (name + ".zip")
    checksum = output.with_suffix(".zip.sha256")
    if output.exists() or checksum.exists():
        raise kit.RuntimeIssue(f"{output.name} 或校验文件已存在，请先移动旧文件。")
    # Keep an original archive intact when one is available. A local directory is
    # an alternative only for operators who kept the installation but not its ZIP.
    original = any(
        (base / sources.PACKAGES / sources.BASE.name).exists() for base in (root, store.parent)
    )
    folder = None if original else clean_whale(root, store)
    packages = []
    if not folder:
        packages.append(sources.BASE)
    if with_community:
        packages.append(sources.SHELL)
    inputs = [
        (pkg, sources.acquire(pkg, root, store.parent / sources.PACKAGES, online=online))
        for pkg in packages
    ]
    client = sources.client_folder(root, store, online=online) if with_community else None
    prefix = name + "/"
    print("正在生成离线包，不包含个人设置、登录状态和聊天数据。", flush=True)
    with tempfile.TemporaryDirectory(dir=directory, prefix="caibao-pack-") as temp:
        pending = Path(temp) / output.name
        with zipfile.ZipFile(pending, "x") as z:
            for filename, sha in sorted(entries.items()):
                src = root / filename
                if not src.resolve().is_relative_to(root.resolve()):
                    raise kit.RuntimeIssue("程序目录包含外部链接，已停止打包。")
                copy_verified(z, prefix + filename, src, sha)
            z.writestr(record(prefix + MANIFEST), manifest)
            parts = prefix + sources.PACKAGES + "/"
            for pkg, source in inputs:
                copy_verified(z, parts + pkg.name, source, pkg.sha256, compressed=False)
            if client:
                for filename, path, expected in qq.members(client):
                    copy_verified(z, parts + qq.FOLDER + "/" + filename, path, expected)
            if folder:
                copy_local_whale(z, parts, folder)
        with zipfile.ZipFile(pending) as z:
            if z.testzip() or len(z.namelist()) != len({n.casefold() for n in z.namelist()}):
                raise kit.RuntimeIssue("整合包校验失败。")
        sha = kit.checksum(pending)
        # Avoid clobbering another export even if it completed during this build.
        if os.name == "nt":
            pending.rename(output)
        else:
            os.link(pending, output)
        with checksum.open("x", encoding="ascii", newline="\n") as f:
            f.write(f"{sha}  {output.name}\n")
    print(f"已保存到 {output}\nSHA-256  {sha}", flush=True)
    return output
