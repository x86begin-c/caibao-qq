"""Native Windows console plus optional isolated personal QQ processes."""

import argparse
import asyncio
import contextlib
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import zipfile
from dataclasses import replace
from pathlib import Path

from app import hosted
from app.compat import DATABASE, PREVIOUS_DATABASE
from scripts import windows_api as win
from scripts import windows_qq as qq
from scripts import windows_runtime as kit
from scripts import windows_sources as sources
from scripts.windows_groups import GroupPipe

MISSING = "这台电脑还没有导入 QQ 运行环境。"
ROOT = Path(__file__).resolve().parents[1]


def confirm_edition(
    store, edition, *, initial=False, on_approved=None, on_progress=None, on_transfer=None
):
    offline = sources.ready_offline(edition, ROOT, store)
    label = "使用本机组件，不联网下载" if offline else "优先使用本机文件，缺少时从 GitHub 下载"
    if offline and sources.bundled(ROOT):
        label = "已找到离线整合包，使用本机组件，不联网下载"
    packages = [edition.base] + ([edition.overlay] if edition.overlay else [])
    paths = "、".join(url.split("/")[3] for item in packages for url in item.urls)
    if edition.client == qq.VERSION:
        packages += [sources.CLIENT, sources.TOOL]
        if not offline:
            label = "优先用本机组件。缺少时从 GitHub 获取程序，用 NuGet 的 7-Zip 解包"
    if not offline:
        label += f"（首次最多约 {sum(pkg.size for pkg in packages) / 1024**2:.1f} MiB）"
        cache = store.parent / sources.PACKAGES
        with contextlib.suppress(OSError, kit.RuntimeIssue):
            if cache.is_dir() and not kit.linked(cache):
                part = sources.partial_path(cache, edition.base)
                retained = sources.partial_size(part, edition.base)
                if retained:
                    label += f"。主组件已保留 {retained * 100 // edition.base.size}%，将从这里继续"
    for item in packages:
        print(item.name, "SHA-256", item.sha256, flush=True)
    choices = (
        "「是」确认并启动　「否」选择已有安装　「取消」只打开后台"
        if initial
        else "「是」确认切换并启动　「否」退出"
    )
    if on_approved:
        choices = "「是」准备组件并打开扫码页　「否」取消本次安装"
    answer = win.ask(
        f"个人 QQ {edition.client}  ·  {edition.label}\n\n"
        f"{label}，核对完整性后启动。\n社区存档来自 {paths}。\n\n"
        "第三方程序可访问本次 QQ 登录状态。请阅读 docs\\qq-components.md。"
        "NapCat 许可限制商用，继续前请确认已获使用授权并信任这些程序。\n\n" + choices,
        cancel=initial,
    )
    if answer:
        if on_approved:
            on_approved()
        return sources.prepare(
            edition,
            ROOT,
            store,
            online=not offline,
            on_progress=on_progress,
            on_transfer=on_transfer,
        )
    if answer is False and initial:
        return select_runtime(store, replace=True)
    return None


def select_runtime(store, source=None, replace=False):
    """Only a local user can install a program. Nothing is accepted through the site."""
    if not source and not replace:
        active = kit.installed(store)
        if active:
            return active
        if sources.bundled(ROOT):
            return confirm_edition(store, sources.WHALE, initial=True)
        source = kit.discover(ROOT)
    if source is None:
        if not replace:
            return confirm_edition(store, sources.WHALE, initial=True)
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


def write_settings(work, port, secret, username=""):
    """Only change the console-owned loopback binding. Retain 2FA and quick-login choices."""
    folder = work / "config"
    folder.mkdir(parents=True, exist_ok=True)
    config = folder / "webui.json"
    settings = json.loads(config.read_text("utf-8-sig")) if config.is_file() else {}
    if not isinstance(settings, dict):
        raise kit.RuntimeIssue("财宝的 QQ 配置文件异常，请从本机备份恢复。")
    settings.update(host="127.0.0.1", port=port, token=secret, disableWebUI=False)
    if username:
        # NapCat-M 4.18.45 uses username/password instead of the classic WebUI token.
        # Do not reset password-change or two-factor requirements in an existing profile.
        settings.update(username=username, password=secret)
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
    def __init__(self, home, count, port, *, needs_install=False, edition=None):
        self.home = home
        self.issues = {}
        self.processes = {}
        self.channels = {}
        self.group = None
        self.setup_state = "available" if needs_install else "ready"
        self.setup_progress = None
        self.setup_download = None
        self.setup_requests = []
        self.closed = False
        self.mode = hosted.Windows(
            home / "profiles",
            count,
            port,
            self.issue,
            needs_install,
            username=edition.username if edition else "",
            component=f"QQ {edition.client} · {edition.label}" if edition else "",
            setup=self if needs_install else None,
            groups=self.channels,
        )

    def request_setup(self):
        """The web page can only request this fixed action on the native launcher."""
        if (
            self.closed
            or not self.mode.needs_install
            or self.setup_state in {"preparing", "confirming", "installing"}
        ):
            return
        current = time.monotonic()
        self.setup_requests = [t for t in self.setup_requests if current - t < 30]
        if len(self.setup_requests) >= 3:
            from app.core import Problem

            raise Problem("已连续请求本机确认，请在 30 秒后重试。")
        self.setup_requests.append(current)
        self.setup_progress = None
        self.setup_download = None
        self.setup_state = "preparing"
        self.issues.clear()
        loop = asyncio.get_running_loop()

        def approved():
            self.setup_state = "installing"

        def progress(percent):
            self.setup_progress = percent

        def transfer(info):
            self.setup_download = info

        def prepare():
            # No GUI, disk hashing or network download on the HTTP event loop.
            # An unanswered native dialog must not keep the launcher alive on exit.
            program, issue = None, ""
            try:
                store = self.home / "runtime"
                program = kit.installed(store)
                if not program and not self.closed:
                    self.setup_state = "confirming"
                    program = confirm_edition(
                        store,
                        sources.WHALE,
                        on_approved=approved,
                        on_progress=progress,
                        on_transfer=transfer,
                    )
            except (OSError, ValueError, zipfile.BadZipFile, kit.RuntimeIssue) as exc:
                # Keep local paths, URLs and driver diagnostics off the web.
                print(
                    str(exc) if isinstance(exc, kit.RuntimeIssue) else "本机 QQ 组件准备失败。",
                    flush=True,
                )
                issue = "组件下载或校验失败，请检查启动窗口、可用空间与网络，再重新准备。"
                with contextlib.suppress(OSError, kit.RuntimeIssue):
                    part = sources.partial_path(self.home / sources.PACKAGES, sources.BASE)
                    kept = sources.partial_size(part, sources.BASE)
                    if 0 < kept < sources.BASE.size:
                        issue = f"下载中断，已保留 {kept * 100 // sources.BASE.size}%。网络恢复后点「重新准备」继续下载。"
            finally:
                if not self.closed:
                    with contextlib.suppress(RuntimeError):
                        loop.call_soon_threadsafe(self.complete_setup, program, issue)

        threading.Thread(target=prepare, name="caibao-qq-setup", daemon=True).start()

    def complete_setup(self, program, issue=""):
        if self.closed or hosted.desktop is not self.mode or not self.mode.needs_install:
            return
        if not program:
            self.setup_state = "failed" if issue else "declined"
            if issue:
                self.issues.update(dict.fromkeys(range(1, self.mode.count + 1), issue))
            return
        edition = sources.identify(program)
        self.mode = replace(
            self.mode,
            needs_install=False,
            setup=None,
            username=edition.username if edition else "",
            component=f"QQ {edition.client} · {edition.label}" if edition else "",
        )
        hosted.desktop = self.mode
        self.issues.clear()
        try:
            self.start(program)
            self.setup_state = "ready"
        except (OSError, ValueError, RuntimeError, kit.RuntimeIssue):
            self.setup_state = "failed"
            self.issues.update(
                dict.fromkeys(
                    range(1, self.mode.count + 1), "无法启动本机 QQ，请关闭财宝后重新启动。"
                )
            )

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
                write_settings(work, port, hosted.access(slot), self.mode.username)
                # Only use the Node host with our pinned, verified Windows bundles.
                # An independently imported application keeps its own entry point.
                managed = sources.identify(program) is not None
                entry = ROOT / "scripts/windows-groups.mjs" if managed else program / "index.js"
                child = subprocess.Popen(
                    [str(program / "node.exe"), str(entry)],
                    cwd=program,
                    env=process_env(work, profile, port, program),
                    stdin=subprocess.PIPE if managed else subprocess.DEVNULL,
                    stdout=subprocess.PIPE if managed else subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    close_fds=True,
                )
                try:
                    self.group.attach(child)
                    if managed:
                        self.channels[slot] = GroupPipe(child)
                except BaseException:
                    child.terminate()
                    child.wait(timeout=5)
                    raise
                self.processes[slot] = child
            except (OSError, ValueError, RuntimeError, kit.RuntimeIssue):
                self.issues[slot] = "无法启动 Windows QQ，请检查目录权限、可用磁盘和运行包。"

    def close(self):
        self.closed = True
        if self.group:
            self.group.close()
        for process in self.processes.values():
            with contextlib.suppress(subprocess.TimeoutExpired, OSError):
                process.wait(timeout=4)
        for channel in self.channels.values():
            channel.close()
        self.channels.clear()


def check_bridge():
    node = ROOT / "runtime/node.exe"
    executable = str(node) if node.is_file() else shutil.which("node")
    try:
        if not executable:
            raise FileNotFoundError
        subprocess.run(
            [executable, str(ROOT / "bridge/worker.cjs"), "--check"],
            cwd=ROOT,
            check=True,
            timeout=20,
            env={
                k: v
                for k, v in os.environ.items()
                if k.upper() in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP"}
            },
        )
    except (OSError, subprocess.SubprocessError):
        raise kit.RuntimeIssue(
            "Icalingua++ 组件缺失或启动失败。请完整解压 Windows 运行包，源码版请检查 Node.js 和 bridge 依赖。"
        ) from None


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
        "scripts.windows_login",
    ):
        importlib.import_module(library)
    ZoneInfo("Asia/Shanghai")
    if not (ROOT / "web/dist/index.html").is_file():
        raise kit.RuntimeIssue("前端资源缺失，请重新解压完整运行包。")
    print(
        f"Windows x64 / Python {sys.version.split()[0]} / FastAPI {version('fastapi')} / SQLite OK"
    )
    if (ROOT / "runtime/node.exe").is_file() or (ROOT / "bridge/node_modules").is_dir():
        check_bridge()
    program = kit.installed(home / "runtime")
    if program:
        edition = sources.identify(program)
        print(
            "个人 QQ 组件已导入", f"{edition.client} · {edition.label}" if edition else "本机组件"
        )
    if sources.bundled(ROOT):
        original = sources.local_whale(ROOT)
        if not original:
            sources.verify(ROOT / sources.PACKAGES / sources.BASE.name, sources.BASE)
        print("随包 QQ 9.9.31 与 NapCat 4.18.42 校验通过")
        latest = ROOT / sources.PACKAGES / sources.SHELL.name
        folder = ROOT / sources.PACKAGES / qq.FOLDER
        if latest.exists() or folder.exists():
            sources.verify(latest, sources.SHELL)
            qq.verify(folder)
            print(f"随包 QQ {qq.VERSION} 与社区核心 4.20.0 校验通过")
    elif not program:
        print("NapCat 尚未导入 QQ 运行环境。使用 Icalingua++ 可跳过该步骤。")
    print("检查完成，未启动 QQ 或读取已有会话。")


def run(argv):
    if os.name != "nt" or sys.maxsize <= 2**32:
        raise kit.RuntimeIssue("本启动器支持 Windows x64。Linux 服务器请使用 sh start.sh qq。")
    parser = argparse.ArgumentParser()
    parser.add_argument("source", nargs="?")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--install", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--edition", choices=sources.EDITIONS)
    mode.add_argument("--bundle", action="store_true")
    mode.add_argument("--icalingua", action="store_true")
    parser.add_argument("--slots", type=int, choices=[1, 2, 3])
    args = parser.parse_args(argv)
    if args.source and (
        args.install or args.edition or args.bundle or args.check or args.icalingua
    ):
        parser.error("选择本地程序时，请勿同时指定其他安装选项。")
    home = Path(
        os.getenv("CAIBAO_WINDOWS_HOME") or Path(os.environ["LOCALAPPDATA"]) / "Caibao"
    ).resolve()
    if args.check:
        return check(home)
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    with win.exclusive(home):
        store = home / "runtime"
        if args.bundle:
            from scripts import windows_bundle

            both = win.ask(
                "生成个人自用的离线整合包\n\n"
                "优先用本机已核验的组件，缺少时从 GitHub 下载。新版 QQ 可能需要从 NuGet 获取 "
                "7-Zip 解包。不会启动 QQ 或复制账号配置和会话。\n\n"
                "请确认你有权使用这些组件，遵守第三方许可。请勿公开转发。\n\n"
                "「是」QQ 9.9.38 + 4.20.0 和小鲸鱼同版\n"
                "「否」仅小鲸鱼同版 QQ 9.9.31 + 4.18.42\n「取消」退出",
                cancel=True,
            )
            if both is not None:
                windows_bundle.build(ROOT, store, ROOT, with_community=both, online=True)
            return
        missing = ""
        program = None
        try:
            if args.edition:
                program = confirm_edition(store, sources.EDITIONS[args.edition])
                if not program:
                    return
            elif not args.icalingua:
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
            if args.edition:
                raise kit.RuntimeIssue("未完成切换，原程序与账号数据已保留。") from None
        slots = home / "slots"
        count = args.slots or int(slots.read_text("ascii") if slots.exists() else 1)
        if not 1 <= count <= hosted.MAX_SLOTS:
            raise kit.RuntimeIssue("账号数只能为 1 至 3。")
        slots.write_text(str(count), encoding="ascii")
        old = ROOT / "data"
        existing = any(
            (old / name).is_file() for name in (DATABASE, PREVIOUS_DATABASE, "master.key")
        )
        os.environ.setdefault("DATA_DIR", str(old if existing else home / "data"))
        with console_socket(home) as sock:
            port = sock.getsockname()[1]
            if args.icalingua:
                check_bridge()
                print("财宝已启用 Icalingua++。请在 QQ 账号管理中扫码登录。", flush=True)
            edition = sources.identify(program)
            if edition:
                print("本次运行 QQ", edition.client, edition.label, flush=True)
            desktop = Desktop(home, count, port, needs_install=program is None, edition=edition)
            hosted.desktop = desktop.mode
            try:
                hosted.initialize()
                if missing:
                    desktop.issues.update(dict.fromkeys(range(1, count + 1), missing))
                desktop.start(program)
                if program:
                    for slot in range(1, count + 1):
                        issue = desktop.issue(slot)
                        print(f"QQ {slot}　{issue or '正在启动'}", flush=True)
                else:
                    print("需要 NapCat 时，点「扫码登录个人 QQ」，按本机提示确认即可。", flush=True)
                serve(sock, port, icalingua=args.icalingua)
            finally:
                desktop.close()
                hosted.desktop = None


def launch_route(icalingua):
    """Open the personal QQ code directly after the first setup, without prompting twice."""
    if icalingua:
        return "#/accounts?new=icalingua"
    desktop = hosted.desktop
    if not desktop or desktop.needs_install or desktop.issue(1):
        return ""
    # Import only after run() has chosen the user's persistent DATA_DIR.
    from sqlalchemy import select

    from app.db import DB, Account

    with DB() as db:
        return "" if db.scalar(select(Account.id).limit(1)) else "#/accounts?new=1"


def serve(sock, port, *, icalingua=False):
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
            win.show_browser(url + launch_route(icalingua))

    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        workers=1,
        access_log=False,
        proxy_headers=False,
        ws_max_size=12582912,
    )
    Server(config).run(sockets=[sock])
