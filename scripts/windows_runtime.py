"""Local import of a user-approved NapCat.Shell.Windows.Node distribution.

Keep runtime files separate from all operator settings, secrets and QQ state.
Nothing here is exposed as an HTTP upload or remote process launcher.
"""

import hashlib
import os
import re
import stat
import tempfile
import zipfile
from contextlib import ExitStack
from itertools import chain
from pathlib import Path, PurePosixPath

ARCHIVE = "NapCat.Shell.Windows.Node.zip"
REQUIRED = {
    "node.exe",
    "index.js",
    "package.json",
    "config.json",
    "wrapper.node",
    "napcat/napcat.mjs",
}
MAX_FILES = 30000
MAX_FILE = 512 * 1024**2
MAX_UNPACKED = 2 * 1024**3
EXCLUDED = {
    "plugins",
    "config",
    "data",
    "user-data",
    "qq",
    "logs",
    "log",
    "cache",
    "profile",
    "nt_qq",
    "backups",
    "backup",
    "temp",
    "tmp",
    "sessions",
}
RESERVED = re.compile(r"(?:con|aux|prn|nul|conin\$|conout\$|com[0-9¹²³]|lpt[0-9¹²³])(?:\.|$)", re.I)


class RuntimeIssue(Exception):
    pass


def checksum(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def linked(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def parts(name):
    result = name.replace("\\", "/").removesuffix("/").split("/")
    if len(result) > 40 or any(
        not part
        or part.endswith((" ", "."))
        or re.search(r'[\x00-\x1f:*?"<>|]', part)
        or RESERVED.match(part)
        or len(part) > 240
        for part in result
    ):
        raise RuntimeIssue("运行包中存在不安全的 Windows 路径，已停止导入。")
    return tuple(result)


def included(parts):
    lower = tuple(x.casefold() for x in parts)
    if any(p.startswith(".") for p in lower):
        return False
    if len(lower) == 1:
        return lower[0] in REQUIRED or lower[0].endswith(".dll")
    if lower[0] == "win64":
        return len(lower) == 2 and lower[1].endswith(".dll")
    if lower[0] != "napcat" or lower[1] in EXCLUDED:
        return False
    if lower[-1].endswith((".log", ".db", ".sqlite", ".pem", ".key", ".bak")):
        return False
    return lower[-1] not in {"webui.json", "napcat.json", "onebot11.json"} and not lower[
        -1
    ].startswith("onebot11_")


def folder_files(source, *, strict=False):
    if linked(source):
        raise RuntimeIssue("请选择实际安装目录，不支持符号链接或目录联接。")

    def denied(error):
        raise RuntimeIssue("无法读取完整的程序目录，请检查本机权限。") from error

    for base, dirs, files in os.walk(source, followlinks=False, onerror=denied):
        folder = Path(base)
        prefix = folder.relative_to(source).parts
        for name in dirs.copy():
            rel = (*prefix, name)
            if not included((*rel, "probe.dll")):
                if strict:
                    raise RuntimeIssue("已安装的程序目录出现额外目录，已停止启动。")
                dirs.remove(name)
            elif linked(folder / name):
                raise RuntimeIssue("运行目录包含链接，已停止导入。")
        for file in files:
            rel = (*prefix, file)
            if not included(rel):
                if strict:
                    # QQ writes this log beside node.exe even with separate profile paths.
                    # Never copy it, follow links or permit other unrecorded files.
                    log = folder / file
                    if rel == ("beacon_report.log",) and not linked(log) and log.is_file():
                        continue
                    raise RuntimeIssue("已安装的程序目录出现额外文件，已停止启动。")
                continue
            item = folder / file
            if linked(item) or not item.is_file():
                raise RuntimeIssue("运行目录包含非常规文件，已停止导入。")
            yield parts("/".join(rel)), item.stat().st_size, lambda p=item: p.open("rb")


def archive_members(archive):
    if len(archive.infolist()) > MAX_FILES:
        raise RuntimeIssue("运行包文件过多，请检查文件来源。")
    files = []
    for item in archive.infolist():
        path = parts(item.orig_filename)
        if item.flag_bits & 1 or stat.S_ISLNK(item.external_attr >> 16):
            raise RuntimeIssue("不支持加密文件或链接，请选择原始发行包。")
        if not item.is_dir():
            files.append((path, item))
    return files


def shell_files(archive):
    for path, item in archive_members(archive):
        rel = ("napcat", *path)
        if included(rel):
            yield rel, item.file_size, lambda i=item: archive.open(i)


def zip_files(archive):
    files = archive_members(archive)
    names = {tuple(s.lower() for s in name) for name, _ in files}
    roots = [
        n[:-1] for n in names if n[-1] == "node.exe" and (*n[:-1], "napcat", "napcat.mjs") in names
    ]
    if len(roots) != 1:
        raise RuntimeIssue(f"请选择完整的 {ARCHIVE}，需要一个独立的 Node 运行目录。")
    prefix = roots[0]
    for path, item in files:
        if tuple(p.lower() for p in path[: len(prefix)]) != prefix:
            continue
        rel = path[len(prefix) :]
        if rel and included(rel):
            yield rel, item.file_size, lambda i=item: archive.open(i)


def copy_files(files, dest):
    seen, total = set(), 0
    for rel, size, opener in files:
        name = "/".join(rel).lower()
        if name in seen:
            raise RuntimeIssue("运行包文件名冲突，已停止导入。")
        seen.add(name)
        total += size
        if size > MAX_FILE or total > MAX_UNPACKED or len(seen) > MAX_FILES:
            raise RuntimeIssue("运行包超出大小限制。")
        target = dest.joinpath(*rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        copied = 0
        with opener() as src, target.open("xb") as out:
            while chunk := src.read(1024**2):
                copied += len(chunk)
                if copied > size:
                    raise RuntimeIssue("运行包内容与声明不符。")
                out.write(chunk)
        if copied != size:
            raise RuntimeIssue("运行包不完整。")
    missing = sorted(REQUIRED - seen)
    if missing:
        raise RuntimeIssue(
            "运行环境缺少 " + "、".join(missing) + "。请选择完整的 Windows Node 包。"
        )


def fingerprint(root, *, strict=False):
    files = []
    for rel, _, _ in folder_files(root, strict=strict):
        files.append(PurePosixPath(*rel).as_posix())
    if not REQUIRED <= {file.lower() for file in files}:
        raise RuntimeIssue("QQ 运行环境不完整，请重新导入。")
    digest = hashlib.sha256()
    for file in sorted(files):
        digest.update(file.encode("utf-8") + b"\x00")
        digest.update(bytes.fromhex(checksum(root / file)))
    return digest.hexdigest()


def check_compatibility(root):
    with (root / "index.js").open("rb") as entry:
        if re.search(rb"""['"]\./napcat\.mjs['"]""", entry.read(256 * 1024)):
            raise RuntimeIssue(
                "此组件依赖独立启动器，请使用财宝内置安装选项或标准 Windows Node 包。"
            )
    with (root / "node.exe").open("rb") as f:
        header = f.read(64)
        if len(header) != 64 or not header.startswith(b"MZ"):
            raise RuntimeIssue("node.exe 不是可识别的 Windows 程序。")
        f.seek(int.from_bytes(header[60:64], "little"))
        if f.read(6) != b"PE\0\0\x64\x86":
            raise RuntimeIssue("此运行包需要 Windows x64 版本的 Node。")
    # Only start builds with the supported isolation settings. Never let older builds
    # silently fall back to the user's desktop QQ or another program's config.
    script = root / "napcat/napcat.mjs"
    with script.open("rb") as f:
        import mmap

        if script.stat().st_size:
            with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as code:
                if all(code.find(key) != -1 for key in (b"NAPCAT_WORKDIR", b"NAPCAT_QQ_DATA_DIR")):
                    return
    raise RuntimeIssue("无法确认此版本支持独立 QQ 数据目录，请换用兼容的 Windows Node 版。")


def normalize(source):
    if source.is_file() and source.name.lower() in ("node.exe", "index.js"):
        source = source.parent
    if (
        source.is_dir()
        and not (source / "node.exe").is_file()
        and (source / "app/node.exe").is_file()
    ):
        return source / "app"
    return source


def open_verified(stack, path, sha):
    fp = stack.enter_context(path.open("rb"))
    if sha and hashlib.file_digest(fp, "sha256").hexdigest() != sha:
        raise RuntimeIssue("选择的文件已更改，请重新核对。")
    fp.seek(0)
    return stack.enter_context(zipfile.ZipFile(fp))


def install(source, store, *, approved=None, shell=None, expected=None, client_files=None):
    """Stage into a fresh directory, then change the pointer only after validation."""
    source = normalize(source)
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=store, prefix="stage-") as work:
        temp = Path(work)
        payload = temp / "program"
        payload.mkdir()
        directory = source.is_dir()
        with ExitStack() as stack:
            if directory:
                files = folder_files(source)
            elif source.is_file() and source.suffix.lower() == ".zip":
                files = zip_files(open_verified(stack, source, approved))
            else:
                raise RuntimeIssue("请提供完整的 Windows Node ZIP 或选择其 node.exe。")
            if client_files is not None and not shell:
                raise RuntimeIssue("更新 QQ 客户端时必须使用已核验的配套 Shell。")
            if shell:
                if not (expected and approved and shell[1]):
                    raise RuntimeIssue("独立 Shell 必须与已核验的 Windows 组件配套使用。")
                # No mixing of old and new Shell files, plug-ins or configurations.
                native = (entry for entry in files if entry[0][0].casefold() != "napcat")
                if client_files is not None:
                    # Keep only the original Node bootstrap. Do not mix QQ client DLLs.
                    bootstrap = (
                        entry
                        for entry in native
                        if entry[0] in {("node.exe",), ("index.js",), ("QQNT.dll",)}
                    )
                    native = chain(bootstrap, client_files)
                files = chain(native, shell_files(open_verified(stack, *shell)))
            copy_files(files, payload)
        check_compatibility(payload)
        digest = fingerprint(payload)
        # Check the actual staged program, including scripts and DLLs, before activation.
        if directory and approved and not shell and digest != approved:
            raise RuntimeIssue("选择的程序文件已更改，请重新核对。")
        if expected and digest != expected:
            raise RuntimeIssue("导入的 QQ 组件与已核验的文件清单不符，保留原有版本。")
        version = store / ("program-" + digest)
        if version.exists():
            if fingerprint(version, strict=True) != digest:
                raise RuntimeIssue("原程序目录已被修改，请先在本机检查运行环境。")
        else:
            payload.rename(version)
        (temp / "active").write_text(digest, encoding="ascii")
        (temp / "active").replace(store / "active")
    return version


def activate_existing(store, digest):
    """Switch only to a version whose entire program still matches the release fingerprint."""
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise RuntimeIssue("组件版本无效。")
    version = store / ("program-" + digest)
    if not version.is_dir() or fingerprint(version, strict=True) != digest:
        raise RuntimeIssue("已安装的组件发生变化，已停止切换。")
    with tempfile.TemporaryDirectory(dir=store, prefix="activate-") as work:
        staging = Path(work) / "active"
        staging.write_text(digest, encoding="ascii")
        staging.replace(store / "active")
    return version


def installed(store):
    marker = store / "active"
    if not marker.is_file():
        return None
    digest = marker.read_text("ascii").strip()
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise RuntimeIssue("运行环境索引损坏，请重新导入。")
    version = store / ("program-" + digest)
    if not version.is_dir() or fingerprint(version, strict=True) != digest:
        raise RuntimeIssue("QQ 程序文件已变化，请检查来源后重新导入。")
    return version


def discover(root):
    options = [root / ARCHIVE, root / "NapCat", root / "NapCat.Shell.Windows.Node"]
    if home := os.getenv("NAPCAT_HOME"):
        options.append(Path(home))
    options.append(Path(r"C:\NapCat"))
    for source in options:
        candidate = normalize(source)
        if candidate.is_file() and candidate.suffix.lower() == ".zip":
            return candidate
        if candidate.is_dir() and all((candidate / path).is_file() for path in REQUIRED):
            return candidate
    return None
