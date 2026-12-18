"""Native Windows console plus optional isolated personal QQ processes."""

import argparse
import contextlib
import json
import os
import socket
import subprocess
import sys
import zipfile
from pathlib import Path

from app import hosted
from scripts import windows_api as win
from scripts import windows_runtime as kit

MISSING = "这台电脑还没有导入 QQ 运行环境。"
ROOT = Path(__file__).resolve().parents[1]


def select_runtime(store, source=None, replace=False):
    """Only a local user can install a program. Nothing is accepted through the site."""
    if not source and not replace:
        active = kit.installed(store)
        if active:
            return active
        source = kit.discover(ROOT)
    if source is None:
        if not replace and not win.ask(
            "首次使用需要导入 QQ 运行环境。\n\n"
            "点「是」选择 NapCat.Shell.Windows.Node.zip，或选择已有安装目录中的 node.exe。\n"
            "点「否」先打开财宝后台，之后可将 ZIP 拖到「启动财宝.cmd」上。\n\n"
            "请只使用来源可信、已获许可的文件。"
        ):
            return None
        source = win.browse()
    while source:
        source = kit.normalize(source)
        if str(source).startswith("\\\\") or not source.exists():
            raise kit.RuntimeIssue("请先将运行包保存到本机，再选择该文件。")
        file = source if source.is_file() else source / "node.exe"
        if not file.is_file():
            raise kit.RuntimeIssue("没有找到 node.exe，请选择 Windows Node 运行包。")
        fingerprint = kit.checksum(file) if source.is_file() else kit.fingerprint(source)
        label = "运行包" if source.is_file() else "所选目录的程序文件"
        trusted = win.ask(
            f"确认导入并运行这个 QQ 组件吗？\n\n{source}\n\n{label} SHA-256\n{fingerprint}\n\n"
            "该程序可以访问此账号的 QQ 登录状态。请核对来源和许可。\n"
            "财宝会单独保存登录数据，保留原程序的配置。\n\n"
            "「是」导入并启动　「否」另选文件　「取消」跳过",
            cancel=True,
        )
        if trusted:
            return kit.install(source, store, approved=fingerprint)
        if trusted is None:
            break
        source = win.browse()
    return None


def local_socket(port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind(("127.0.0.1", port))
        return sock
    except BaseException:
        sock.close()
        raise


def console_socket(home):
    marker = home / "console-port"
    value = os.getenv("PORT") or (marker.read_text("ascii").strip() if marker.is_file() else "")
    try:
        ports = [int(value)] if value else [3000, 31760, 31761]
    except ValueError:
        raise kit.RuntimeIssue("财宝管理端口无效，请检查 PORT。") from None
    for port in ports:
        if not 1 <= port <= 65535 or port in hosted.WINDOWS_PORTS:
            continue
        try:
            sock = local_socket(port)
        except OSError:
            continue
        try:
            marker.write_text(str(port), encoding="ascii")
            return sock
        except BaseException:
            sock.close()
            raise
    raise kit.RuntimeIssue("财宝管理端口不可用。请关闭占用该端口的服务，或在首次配对前设置 PORT。")


def write_settings(work, port, secret):
    """Only change the console-owned loopback binding. Retain 2FA and quick-login choices."""
    folder = work / "config"
    folder.mkdir(parents=True, exist_ok=True)
    config = folder / "webui.json"
    settings = json.loads(config.read_text("utf-8-sig")) if config.is_file() else {}
    if not isinstance(settings, dict):
        raise kit.RuntimeIssue("财宝的 QQ 配置文件异常，请从本机备份恢复。")
    settings.update(host="127.0.0.1", port=port, token=secret, disableWebUI=False)
    tmp = folder / "webui.new"
    tmp.write_text(json.dumps(settings, ensure_ascii=False), encoding="utf-8")
    tmp.replace(config)
    # The WebUI can read onebot11.json before it has generated a per-QQ file.
    # Do not inherit the sample HTTP / WebSocket listeners or another bot's clients.
    defaults = {
        "onebot11.json": {
            "network": {
                "httpServers": [],
                "httpSseServers": [],
                "httpClients": [],
                "websocketServers": [],
                "websocketClients": [],
                "plugins": [],
            }
        },
        "napcat.json": {"fileLog": False, "consoleLog": False},
    }
    for name, data in defaults.items():
        target = folder / name
        if not target.exists():
            new = target.with_suffix(".new")
            new.write_text(json.dumps(data), encoding="utf-8")
            new.replace(target)


def process_env(work, profile, port, program):
    # The client should not inherit console database credentials, API keys or Node hooks.
    names = {
        "WINDIR",
        "SYSTEMROOT",
        "SYSTEMDRIVE",
        "USERPROFILE",
        "HOMEDRIVE",
        "HOMEPATH",
        "USERNAME",
        "USERDOMAIN",
        "COMPUTERNAME",
        "LOCALAPPDATA",
        "APPDATA",
        "PROGRAMDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "COMMONPROGRAMFILES",
        "COMMONPROGRAMFILES(X86)",
        "TEMP",
        "TMP",
        "PROCESSOR_ARCHITECTURE",
        "NUMBER_OF_PROCESSORS",
        "OS",
        "COMSPEC",
        "PUBLIC",
        "PATHEXT",
        "ALLUSERSPROFILE",
        "PROGRAMW6432",
        "COMMONPROGRAMW6432",
    }
    env = {k: v for k, v in os.environ.items() if k.upper() in names}
    system = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    env.update(
        PATH=";".join(map(str, (program, system / "System32", system))),
        NAPCAT_WORKDIR=str(work),
        NAPCAT_QQ_DATA_DIR=str(profile),
        NAPCAT_WEBUI_PREFERRED_PORT=str(port),
    )
    # WebUI reads its own isolated webui.json. Do not print a token or put it in argv.
    return env


class Desktop:
    def __init__(self, home, count, port, *, needs_install=False):
        self.home = home
        self.issues = {}
        self.processes = {}
        self.group = None
        self.mode = hosted.Windows(home / "profiles", count, port, self.issue, needs_install)

    def issue(self, slot):
        if slot in self.issues:
            return self.issues[slot]
        proc = self.processes.get(slot)
        if not proc:
            return MISSING
        if proc.poll() is not None:
            return "Windows QQ 已停止。请关闭财宝后重新启动，并检查运行包和系统兼容性。"
        return ""

    def start(self, program):
        if not program:
            return
        self.group = win.ProcessGroup()
        for slot in range(1, self.mode.count + 1):
            port = hosted.WINDOWS_PORTS[slot - 1]
            try:
                with local_socket(port):
                    pass
            except OSError:
                self.issues[slot] = (
                    f"本机端口 {port} 已被使用，未连接占用端口的程序。请释放端口后重启财宝。"
                )
                continue
            base = self.mode.root / f"qq{slot}"
            work, profile = base / "work", base / "client"
            try:
                profile.mkdir(parents=True, exist_ok=True)
                write_settings(work, port, hosted.access(slot))
                child = subprocess.Popen(
                    [str(program / "node.exe"), str(program / "index.js")],
                    cwd=program,
                    env=process_env(work, profile, port, program),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    close_fds=True,
                )
                try:
                    self.group.attach(child)
                except BaseException:
                    child.terminate()
                    child.wait(timeout=5)
                    raise
                self.processes[slot] = child
            except (OSError, ValueError, RuntimeError, kit.RuntimeIssue):
                self.issues[slot] = "无法启动 Windows QQ，请检查目录权限、可用磁盘和运行包。"

    def close(self):
        if self.group:
            self.group.close()
        for process in self.processes.values():
            with contextlib.suppress(subprocess.TimeoutExpired, OSError):
                process.wait(timeout=4)


def check(home):
    import importlib
    from importlib.metadata import version
    from zoneinfo import ZoneInfo

    for library in (
        "fastapi",
        "sqlalchemy",
        "uvicorn",
        "apscheduler",
        "httpx",
        "websockets",
        "argon2",
        "cryptography.fernet",
        "sqlite3",
    ):
        importlib.import_module(library)
    ZoneInfo("Asia/Shanghai")
    if not (ROOT / "web/dist/index.html").is_file():
        raise kit.RuntimeIssue("前端资源缺失，请重新解压完整运行包。")
    print(
        f"Windows x64 / Python {sys.version.split()[0]} / FastAPI {version('fastapi')} / SQLite OK"
    )
    print("个人 QQ 组件已导入" if kit.installed(home / "runtime") else MISSING)
    print("检查完成，未启动 QQ 或读取已有会话。")


def run(argv):
    if os.name != "nt" or sys.maxsize <= 2**32:
        raise kit.RuntimeIssue("本启动器支持 Windows x64。Linux 服务器请使用 sh start.sh qq。")
    parser = argparse.ArgumentParser()
    parser.add_argument("source", nargs="?")
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--slots", type=int, choices=[1, 2, 3])
    args = parser.parse_args(argv)
    home = Path(
        os.getenv("CAIBAO_WINDOWS_HOME") or Path(os.environ["LOCALAPPDATA"]) / "Caibao"
    ).resolve()
    if args.check:
        return check(home)
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    with win.exclusive(home):
        store = home / "runtime"
        missing = ""
        program = None
        try:
            program = select_runtime(
                store, Path(args.source) if args.source else None, args.install
            )
        except (OSError, ValueError, zipfile.BadZipFile, kit.RuntimeIssue) as exc:
            missing = (
                str(exc)
                if isinstance(exc, kit.RuntimeIssue)
                else "运行包无法读取，请核对文件完整性和本机目录权限。"
            )
            print(missing, flush=True)
        slots = home / "slots"
        count = args.slots or int(slots.read_text("ascii") if slots.exists() else 1)
        if not 1 <= count <= hosted.MAX_SLOTS:
            raise kit.RuntimeIssue("账号数只能为 1 至 3。")
        slots.write_text(str(count), encoding="ascii")
        old = ROOT / "data"
        existing = (old / "yunqiao.db").is_file() or (old / "master.key").is_file()
        os.environ.setdefault("DATA_DIR", str(old if existing else home / "data"))
        with console_socket(home) as sock:
            port = sock.getsockname()[1]
            desktop = Desktop(home, count, port, needs_install=program is None)
            hosted.desktop = desktop.mode
            try:
                hosted.initialize()
                if missing:
                    desktop.issues.update(dict.fromkeys(range(1, count + 1), missing))
                desktop.start(program)
                for slot in range(1, count + 1):
                    issue = desktop.issue(slot)
                    print(f"QQ {slot}　{issue or '正在启动'}", flush=True)
                serve(sock, port)
            finally:
                desktop.close()
                hosted.desktop = None


def serve(sock, port):
    import uvicorn

    from app.auth import setup_file
    from app.main import app

    class Server(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if not self.started:
                return
            if setup_file.is_file():
                print("首次创建管理员的一次性初始化码", setup_file.read_text().strip(), flush=True)
            url = f"http://127.0.0.1:{port}/"
            print("财宝管理后台", url, flush=True)
            print("保持这个窗口打开。按 Ctrl+C 停止财宝与本次启动的 QQ。", flush=True)
            win.show_browser(url)

    config = uvicorn.Config(
        app, host="127.0.0.1", port=port, workers=1, access_log=False, ws_max_size=12582912
    )
    Server(config).run(sockets=[sock])
