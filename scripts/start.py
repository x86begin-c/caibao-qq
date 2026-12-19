"""Launch the native edition on Windows/Linux without a global pip installation."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
ENV = ROOT / ".venv"
PY = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
BUILD = WEB / "dist" / "index.html"
BUNDLE = BUILD.parent / ".bundle-sha256"


def execute(command, cwd=ROOT):
    subprocess.run([str(x) for x in command], cwd=cwd, check=True)


def web_sources():
    inputs = [
        WEB / k
        for k in (
            "package.json",
            "package-lock.json",
            "index.html",
            "tsconfig.json",
            "vite.config.ts",
        )
    ]
    inputs.extend(
        p for folder in [WEB / "src", WEB / "public"] for p in folder.rglob("*") if p.is_file()
    )
    return inputs


def web_fingerprint():
    """ZIP extractors on Windows can reset timestamps. Verify the actual bundled files."""
    files = web_sources() + [p for p in BUILD.parent.rglob("*") if p.is_file() and p != BUNDLE]
    sha = hashlib.sha256()
    for file in sorted(files, key=lambda f: f.relative_to(WEB).as_posix()):
        if file.name in (".DS_Store", "Thumbs.db", "desktop.ini"):
            continue
        sha.update(file.relative_to(WEB).as_posix().encode("utf-8") + b"\0")
        sha.update(hashlib.sha256(file.read_bytes()).digest())
    return sha.hexdigest()


def needs_build():
    if not BUILD.is_file():
        return True
    if BUNDLE.is_file():
        return BUNDLE.read_text("ascii").strip() != web_fingerprint()
    return any(f.stat().st_mtime > BUILD.stat().st_mtime + 1 for f in web_sources())


def prepare_bridge():
    """Keep NapCat available when optional local Node dependencies are unavailable."""
    bridge = ROOT / "bridge"
    lock = bridge / "package-lock.json"
    marker = bridge / "node_modules/.caibao-lock"
    package = marker.parent / "oicq-icalingua-plus-plus/package.json"
    digest = hashlib.sha256(lock.read_bytes()).hexdigest()
    if package.is_file() and marker.is_file() and marker.read_text("ascii") == digest:
        return
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        print("Icalingua++ 需要 Node.js 22.12+ 和 npm。NapCat 模式仍可使用。", flush=True)
        return
    try:
        execute([npm, "ci", "--ignore-scripts", "--no-fund", "--no-audit"], bridge)
        marker.write_text(digest, encoding="ascii")
    except (OSError, subprocess.CalledProcessError):
        print(
            "Icalingua++ 安装失败。可运行 npm ci --ignore-scripts --prefix bridge 重试。",
            flush=True,
        )


def prepare():
    if sys.version_info < (3, 11):  # noqa: UP036
        raise SystemExit("Please install Python 3.11 or newer (3.12 recommended).")
    if not PY.exists():
        import venv

        venv.create(ENV, with_pip=True)
    lock = ROOT / "requirements.txt"
    marker = ENV / ".caibao-deps"
    sha = hashlib.sha256(lock.read_bytes()).hexdigest()
    if not marker.exists() or marker.read_text() != sha:
        execute([PY, "-m", "pip", "install", "--disable-pip-version-check", "-r", lock])
        marker.write_text(sha)
    if needs_build():
        npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
        if not npm:
            raise SystemExit("Install Node.js 22.12+ or use a release containing web/dist.")
        execute([npm, "ci", "--no-fund", "--no-audit"], WEB)
        execute([npm, "run", "build"], WEB)
        BUNDLE.write_text(web_fingerprint(), encoding="ascii")
    prepare_bridge()


def main():
    os.chdir(ROOT)
    portable = Path(sys.executable).resolve() == (ROOT / "runtime/python.exe").resolve()
    if "--serve" not in sys.argv and not portable:
        prepare()
        command = [str(PY), str(Path(__file__).resolve()), "--serve", *sys.argv[1:]]
        if os.name == "nt":
            return subprocess.call(command)
        os.execv(str(PY), command)
    sys.path.insert(0, str(ROOT))
    if "--windows" in sys.argv:
        from scripts.windows_desktop import kit, run

        try:
            return run(sys.argv[sys.argv.index("--windows") + 1 :])
        except kit.RuntimeIssue as exc:
            raise SystemExit(str(exc)) from None
        except OSError as exc:
            raise SystemExit(f"启动未完成，{exc}") from None

    import uvicorn

    from app.auth import initialize, setup_file
    from app.db import initialize_schema

    initialize_schema()
    initialize()
    if setup_file.is_file():
        print("一次性初始化码", setup_file.read_text().strip(), flush=True)
    host = os.getenv("BIND_HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "3000"))
    print(f"财宝运营中心 http://127.0.0.1:{port}/", flush=True)
    uvicorn.run(
        "app.main:app", host=host, port=port, workers=1, access_log=False, ws_max_size=12582912
    )


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        pass
    except subprocess.CalledProcessError as exc:
        raise SystemExit(exc.returncode) from exc
