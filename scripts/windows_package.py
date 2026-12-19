"""Build the offline Windows x64 console from pinned CPython and PyPI wheels.

No QQ software or local user profiles are read during this build.
"""

import argparse
import hashlib
import json
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = json.loads((ROOT / "web/package.json").read_text("utf-8"))["version"]
NAME = "caibao-" + VERSION
WINDOWS = NAME + "-windows-x64"
PY_VERSION = "3.14.11"
PY_ARCHIVE = f"python-{PY_VERSION}-embed-amd64.zip"
PY_URL = f"https://www.python.org/ftp/python/{PY_VERSION}/{PY_ARCHIVE}"
PY_SHA256 = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
LOCK = ROOT / "requirements-windows.txt"


def sha256(file):
    with file.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def runtime(cache: Path, dest: Path):
    cache.mkdir(parents=True, exist_ok=True)
    python = cache / PY_ARCHIVE
    if not python.is_file():
        with urllib.request.urlopen(PY_URL, timeout=90) as response:
            data = response.read(24 * 1024 * 1024)
        if hashlib.sha256(data).hexdigest() != PY_SHA256:
            raise ValueError("Unexpected CPython archive")
        python.write_bytes(data)
    if sha256(python) != PY_SHA256:
        raise ValueError("Invalid CPython package hash")
    dest.mkdir(parents=True)
    with zipfile.ZipFile(python) as z:
        z.extractall(dest)
    # _pth suppresses registry entries, PYTHONPATH and the caller's working directory.
    (dest / "python314._pth").write_text("python314.zip\n.\npackages\n..\n", encoding="ascii")
    wheels = cache / "wheels"
    wheels.mkdir(exist_ok=True)
    flags = [
        "--platform",
        "win_amd64",
        "--python-version",
        "3.14",
        "--implementation",
        "cp",
        "--abi",
        "cp314",
        "--only-binary=:all:",
        "--no-deps",
        "--require-hashes",
        "-r",
        str(LOCK),
    ]
    pip = [sys.executable, "-m", "pip", "--disable-pip-version-check"]
    hashes = {
        line.split("--hash=sha256:")[-1]
        for line in LOCK.read_text().splitlines()
        if "--hash=sha256:" in line
    }
    found = {sha256(path) for path in wheels.glob("*.whl")}
    if not hashes <= found:
        subprocess.run([*pip, "download", "--dest", str(wheels), *flags], check=True)
    # pip installs .data files, native extensions, package metadata and original licenses.
    packages = dest / "packages"
    subprocess.run(
        [
            *pip,
            "install",
            "--no-index",
            "--no-compile",
            "--target",
            str(packages),
            "--find-links",
            str(wheels),
            *flags,
        ],
        check=True,
    )
    for sub in ("bin", "Scripts"):
        # Generated build-host command wrappers are unnecessary for the embedded interpreter.
        if (packages / sub).exists():
            shutil.rmtree(packages / sub)
    installed = [p for p in packages.glob("*.dist-info") if p.is_dir()]
    if len(installed) != len(hashes):
        raise ValueError("Windows dependency set does not match the lock")
    for pkg in installed:
        if not any(
            p.is_file() and p.name.lower().startswith(("licen", "copying")) for p in pkg.rglob("*")
        ):
            raise ValueError("Missing third-party notices for " + pkg.name)
    assert (dest / "LICENSE.txt").is_file() and (dest / "python.exe").is_file()


def build(cache: Path):
    source = ROOT / (NAME + ".zip")
    if sha256(source) != source.with_suffix(".zip.sha256").read_text().split()[0]:
        raise ValueError("Create and verify the standard release first")
    output = ROOT / (WINDOWS + ".zip")
    with tempfile.TemporaryDirectory() as folder:
        directory = Path(folder) / "runtime"
        runtime(cache, directory)
        with (
            zipfile.ZipFile(source) as z,
            zipfile.ZipFile(
                output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
            ) as bundle,
        ):
            files = {}

            def add(name, body):
                files[name] = hashlib.sha256(body).hexdigest()
                record = zipfile.ZipInfo(WINDOWS + "/" + name)
                record.create_system = 3
                record.external_attr = (stat.S_IFREG | 0o644) << 16
                bundle.writestr(record, body, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)

            for item in z.namelist():
                if not item.startswith(NAME + "/"):
                    raise ValueError("Unexpected source ZIP layout")
                add(item.removeprefix(NAME + "/"), z.read(item))
            for file in sorted(directory.rglob("*")):
                if file.is_file():
                    if file.is_symlink() or file.suffix == ".pyc":
                        raise ValueError("Unexpected runtime file " + file.name)
                    add(file.relative_to(directory.parent).as_posix(), file.read_bytes())
            add("启动财宝.cmd", z.read(NAME + "/start-windows.cmd"))
            add("导入 QQ 组件.cmd", b'@echo off\r\n"%~dp0start-windows.cmd" --install\r\n')
            for title, edition in [
                ("使用新版 QQ 核心.cmd", "latest"),
                ("切回小鲸鱼版本.cmd", "whale"),
            ]:
                add(
                    title,
                    f'@echo off\r\n"%~dp0start-windows.cmd" --edition {edition}\r\n'.encode(
                        "ascii"
                    ),
                )
            add(
                "生成离线整合包.cmd",
                b'@echo off\r\ncall "%~dp0start-windows.cmd" --bundle\r\nif not "%CAIBAO_NO_PAUSE%"=="1" pause\r\n',
            )
            add(
                "使用说明.txt",
                b"\xef\xbb\xbf"
                + z.read(NAME + "/docs/windows.txt")
                .replace(b"\r\n", b"\n")
                .replace(b"\n", b"\r\n"),
            )
            add(
                "runtime/caibao-files.json",
                json.dumps(
                    {"version": VERSION, "files": files},
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8"),
            )
    with zipfile.ZipFile(output) as bundle:
        if bundle.testzip() or len({k.lower() for k in bundle.namelist()}) != len(
            bundle.namelist()
        ):
            raise ValueError("Invalid or duplicate Windows package entry")
    hash_value = sha256(output)
    output.with_suffix(".zip.sha256").write_text(
        hash_value + "  " + output.name + "\n", encoding="ascii", newline="\n"
    )
    print(output.name, output.stat().st_size, "bytes", hash_value)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--cache", type=Path, default=ROOT / "scratch/windows-cache")
    build(cli.parse_args().cache.resolve())
