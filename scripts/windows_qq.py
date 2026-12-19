"""Select verified QQ 9.9.38 Windows files. Never execute the QQ installer."""

import hashlib
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from scripts import windows_runtime as kit

VERSION = "9.9.38-55398"
FOLDER = "QQNT-" + VERSION
# Exact 7z MSI/101 resource within the pinned, signed Tencent x64 installer.
# Do not scan for magic bytes: the file contains several unrelated 7z streams.
OFFSET = 160568
LENGTH = 331618971
RESOURCE = "366fa3c58b3a1da165348ca7e1ada1006fcc982f26a50b623d5b8e620356c934"
EXTRACTOR = "574bb90d17732f3cc4145fd4ba12d8f29b9d63400881c0e6fe3110c88b0485de"
FILES = {
    "LightQuic.dll": "fc5a4c345e9d61301c96f4c04fd88d566f38d9d98e986d82b24b361bbd888739",
    "QBar.dll": "7310e331857f07583ef88be248f51fe29c2ba7967d63b4d0c8fc7349c172b40b",
    "avif_convert.dll": "c8da5c4cc82abaf23f65034dc6748ccc3e6f1e75734aeb49a489780387d905da",
    "broadcast_ipc.dll": "c9235cb58ebc54bbb7ae4de947cdbce2fa48f19a2e89cfff988499e16ec4bd67",
    "config.json": "40279a6513b354ff3b65cba9f3074d2227c02f74c6b4c01341e1d5a6f403faef",
    "crypto.dll": "6d3c55cdd4a76f097538a190637c9b3f2ca3e887a318cce8eebad0673fc7f5a6",
    "libglib-2.0-0.dll": "9b68065b80b1a80385bb9f59d35f9c46190674cf6273e09be2cf3ddc813b489b",
    "libgobject-2.0-0.dll": "8430ca52f5e4492afebb84bb7a25d47f9cf4add30c8b87f1244abe5f06107b42",
    "libvips-42.dll": "b699c229a3c640f1cde2d91d25f635af3682514e019d6565458db5666d4a28e2",
    "ncnn.dll": "8ad690a3b93f7029494a554cb84d2e45a13d7b1dc6a42b62f2981065d7bd160d",
    "opencv.dll": "7c790f28d41fda5f7cd7c78fe9a4600a344a25456de3a6f6a62476b4fa8248e0",
    "package.json": "96c0e19225a593677ba0699597e2cf7dba7db672d80aa8addac7c8ff287dc535",
    "ssl.dll": "43f81f27a676023fdc85e27332d17a90eb1597e6ad4d63f2c7f0de3b55b31b2e",
    "win64/SSOShareInfoHelper64.dll": "c3f7b68f0932791cf235dad157a9d240e965ba04fc2d5e920413a9c192607383",
    "win64/parent-ipc-core-x64.dll": "0b747a3c5dcac806abeb69fe961940ff717ff5f879da8f19ae12770ee06f96e3",
    "wrapper.node": "db0a08cdb62c49fc3cb324e4a004e85f8950d553eccded1af85f8f6eff95ca1b",
}


def members(folder):
    """Read precisely the release's 16 entries, never a whole client or account directory."""
    if not folder.is_dir() or kit.linked(folder):
        raise kit.RuntimeIssue("缺少完整的 QQ 客户端组件，或本地组件目录为链接。")
    for name, sha in FILES.items():
        path = folder / name
        if (
            not path.is_file()
            or kit.linked(path.parent)
            or kit.linked(path)
            or path.stat().st_size > kit.MAX_FILE
            or kit.checksum(path) != sha
        ):
            raise kit.RuntimeIssue(f"QQ {VERSION} 的 {name} 文件与核验记录不符，已停止。")
        yield name, path, sha


def verify(folder):
    for _ in members(folder):
        pass
    return folder


def client_files(folder):
    for name, path, _ in members(folder):
        yield kit.parts(name), path.stat().st_size, lambda p=path: p.open("rb")


def extract_tool(package, temp):
    """The standalone x64 tool also matches the original ip7z/7zip 25.01 release."""
    tool = temp / "7za.exe"
    with zipfile.ZipFile(package) as archive:
        item = archive.getinfo("tools/x64/7za.exe")
        if item.file_size != 1334784:
            raise kit.RuntimeIssue("7-Zip x64 版本不符，未运行。")
        with archive.open(item) as src, tool.open("xb") as dest:
            shutil.copyfileobj(src, dest)
    if kit.checksum(tool) != EXTRACTOR:
        raise kit.RuntimeIssue("7-Zip x64 摘要不符，未运行。")
    return tool


def read_resource(installer, target):
    remaining = LENGTH
    digest = hashlib.sha256()
    with installer.open("rb") as src, target.open("xb") as dest:
        src.seek(OFFSET)
        while remaining:
            chunk = src.read(min(remaining, 1024 * 1024))
            if not chunk:
                raise kit.RuntimeIssue("QQ 客户端安装文件不完整。")
            remaining -= len(chunk)
            digest.update(chunk)
            dest.write(chunk)
    if digest.hexdigest() != RESOURCE:
        raise kit.RuntimeIssue("QQ 客户端安装资源与核验版本不符，已停止。")


def source_name(name):
    if name == "config.json":
        return "Files/versions/config.json"
    return f"Files/versions/{VERSION}/resources/app/{name}"


def unpack(installer, package, cache):
    """Only run the pinned extractor against the pinned inner resource, in a fresh directory."""
    print(f"正在提取 QQ {VERSION}，不会运行 QQ 安装向导。", flush=True)
    location = cache / FOLDER
    with tempfile.TemporaryDirectory(dir=cache, prefix="qqnt-") as tmp:
        work = Path(tmp)
        read_resource(installer, work / "QQNT.7z")
        tool = extract_tool(package, work)
        system = Path(os.environ.get("SystemRoot", r"C:\Windows"))
        env = {
            "SystemRoot": str(system),
            "WINDIR": str(system),
            "PATH": str(system / "System32"),
            "TEMP": tmp,
            "TMP": tmp,
        }
        try:
            subprocess.run(
                [
                    str(tool),
                    "x",
                    "-t7z",
                    "-y",
                    "-bd",
                    "-bb0",
                    "QQNT.7z",
                    *(source_name(n) for n in FILES),
                ],
                cwd=work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=300,
                check=True,
                close_fds=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError):
            raise kit.RuntimeIssue(
                "新版 QQ 文件解压失败。请检查磁盘空间，或先使用小鲸鱼同版。"
            ) from None
        staged = work / "client"
        for name in FILES:
            target = staged / name
            target.parent.mkdir(parents=True, exist_ok=True)
            (work / source_name(name)).rename(target)
        verify(staged)
        staged.rename(location)
    return location
