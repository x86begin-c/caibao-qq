"""One-account Linux upgrade for an existing Compose deployment. Python 3.10+, stdlib only.

Run with --check first, or use the verified Linux zipapp with --apply. Never
forward the Docker socket or a host credential to either application container.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

VERSION = "1.8.19"
PREVIOUS = "1.8.18"
MANAGED = (
    PREVIOUS,
    "1.8.17",
    "1.8.16",
    "1.8.15",
    "1.8.14",
    "1.8.13",
    "1.8.12",
    "1.8.11",
    "1.8.10",
    "1.8.9",
    "1.8.8",
    "1.8.7",
    "1.8.6",
)
SUPPORTED = ("1.8.4", "1.8.5", *MANAGED, VERSION)
UPSTREAM = "ghcr.io/xueyuanpang-google/napcat@sha256:062a222b39540fbe2d825502cf47938905b0f7813eda382b432c954bc36fda4d"
UPSTREAM_ID = "sha256:f4111095de91cdd40bac7ad56667c85ffafb9af18d6244e1256d30e1c4e0f573"
MIB = 1024**2
ROOT = Path("/var/lib/caibao-deploy")
OVERLAY = "compose.server.json"
PAIR = "qq1_pair"
NETWORK = "qq1_private"
VOLUMES = {
    PAIR: "/run/caibao-slot",
    "qq1_config": "/app/napcat/config",
    "qq1_session": "/app/.config/QQ",
}
CONSOLE_DOCKERFILE = """ARG BASE
FROM ${BASE}
COPY app/ /app/app/
COPY web/dist/ /app/web/dist/
COPY bridge/ /app/bridge/
"""

# A dedicated helper mounts only an empty/reused, project-owned pairing volume.
# It never sees the application database, client profile or Docker socket.
PAIR_INIT = """
import os, secrets, stat, re, sys
from pathlib import Path
d=Path('/run/caibao/qq1')
k=d/'webui-key'
uid=int(sys.argv[1])
assert d.is_dir() and not d.is_symlink()
assert all(p.name in {'webui-key','start-requested','friends.sock','groups.sock'} or re.fullmatch(r'\\.new-[0-9a-f]{16}',p.name) for p in d.iterdir())
for sock in (d/'friends.sock', d/'groups.sock'):
    if sock.exists() or sock.is_symlink():
        assert stat.S_ISSOCK(sock.lstat().st_mode) and sock.lstat().st_uid == uid
marker=d/'start-requested'
assert not marker.is_symlink()
if marker.exists():
    m=marker.lstat()
    assert stat.S_ISREG(m.st_mode) and m.st_nlink==1 and not m.st_size and k.exists()
os.umask(0o077)
if not k.exists():
    assert not k.is_symlink()
    tmp=d/('.new-'+secrets.token_hex(8))
    try:
        with open(tmp,'xb') as f:
            f.write(secrets.token_hex(32).encode('ascii'))
            f.flush()
            os.fsync(f.fileno())
        os.link(tmp,k)
    finally:
        tmp.unlink(missing_ok=True)
s=k.lstat()
assert stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_size==64
assert re.fullmatch(rb'[a-f0-9]{64}',k.read_bytes())
os.chown(k,uid,10001,follow_symlinks=False)
os.chown(d,uid,10001,follow_symlinks=False)
os.chmod(k,0o600 if uid==10001 else 0o640)
os.chmod(d,0o700 if uid==10001 else 0o710)
print('PAIR_READY')
"""

CHECK_KEY = """
from app.hosted import access,initialize
initialize()
if len(access(1))!=64:
    raise RuntimeError('bad pairing data')
print('PAIR_VALID')
"""


# This runs using the console image, with no database or production environment.
# No QR code, QQ number, cookie or exception text is emitted to the host.
PROBE = """
import asyncio, contextlib
from app import hosted
from app.napcat_client import WebUI, parse_access

async def verify():
    base = hosted.endpoints()[0]
    if base != 'http://qq1:6099':
        return 'CONFIG'
    client = WebUI(base)
    for _ in range(36):
        try:
            if not await client.authorize(parse_access(hosted.access(1), base), ''):
                return 'TOTP'
            break
        except Exception:
            await asyncio.sleep(2)
    else:
        return 'PAIR'
    try:
        if (await client.version()).lstrip("vV") != "4.18.42":
            return "VERSION"
        for attempt in range(30):
            try:
                state = await client.state()
                if state["isLogin"]:
                    await client.identity()
                    return "ONLINE"
                if (await client.scan(refresh=attempt in (4, 18)))["phase"] == "qr":
                    return "QR"
            except Exception:
                pass
            await asyncio.sleep(2)
        return 'NOQR'
    finally:
        with contextlib.suppress(Exception):
            await client.request("auth/logout")
print('CAIBAO_PROBE=' + asyncio.run(verify()), flush=True)
"""

BACKUP = """
import os, sqlite3
from app.compat import local_database
from pathlib import Path
p = local_database(Path('/app/data'))
assert p.is_file() and not p.is_symlink() and p.stat().st_size > 0
assert os.getenv('CAIBAO_KEY') or os.getenv('YUNQIAO_KEY') or (p.parent/'master.key').is_file()
os.umask(0o077)
d = p.parent / 'backups'
assert not d.is_symlink()
d.mkdir(exist_ok=True)
out = d / 'before-qq-1.8.19.sqlite3'
assert not out.is_symlink()
if not out.exists():
    import tempfile
    with tempfile.NamedTemporaryFile(dir=d) as f:
        with sqlite3.connect(p.as_uri()+'?mode=ro', uri=True) as src, sqlite3.connect(f.name) as dst:
            src.backup(dst)
            assert dst.execute("PRAGMA integrity_check").fetchall() == [('ok',)]
            assert not dst.execute("PRAGMA foreign_key_check").fetchall()
        os.link(f.name, out)
else:
    with sqlite3.connect(out.as_uri()+'?mode=ro', uri=True) as old:
        assert old.execute("PRAGMA integrity_check").fetchall() == [('ok',)]
        assert not old.execute("PRAGMA foreign_key_check").fetchall()
"""


# Linux records the accepted AF_UNIX connection in the connecting client's
# network namespace. A listener in the console alone does not prove readiness.
CHANNEL_CHECK = """
from pathlib import Path
if Path('/dev/shm/caibao-standby').is_file() and not Path('/run/caibao-slot/start-requested').exists():
    print('STANDBY')
else:
    sockets=Path('/proc/net/unix').read_text().splitlines()
    connected={row.split()[-1] for row in sockets if len(row.split())==8 and row.split()[5]=='03'}
    print('CONNECTED' if all(any(p.endswith('/qq1/'+channel+'.sock') for p in connected)
                             for channel in ('friends', 'groups')) else 'WAIT')
"""


CHECK_DATABASE = """
import os, sqlite3
from app.compat import local_database
from pathlib import Path
p = local_database(Path('/app/data'))
assert p.is_file() and not p.is_symlink() and p.stat().st_size > 0
assert os.getenv('CAIBAO_KEY') or os.getenv('YUNQIAO_KEY') or (p.parent/'master.key').is_file()
with sqlite3.connect(p.as_uri()+'?mode=ro', uri=True) as db:
    assert db.execute("PRAGMA integrity_check").fetchall() == [('ok',)]
    assert not db.execute("PRAGMA foreign_key_check").fetchall()
"""


ONLINE = """
import hashlib, json, sqlite3
from pathlib import Path
from app.compat import local_database
p = local_database(Path('/app/data'))
with sqlite3.connect(p.as_uri()+'?mode=ro', uri=True) as db:
    rows = db.execute('''SELECT a.id, a.qq FROM accounts a JOIN napcat_bindings b
                         ON a.id=b.account WHERE a.online AND a.enabled AND b.configured
                         ORDER BY a.id''').fetchall()
print(hashlib.sha256(json.dumps(rows).encode()).hexdigest() if rows else '-')
"""


class Stop(RuntimeError):
    """Only fixed, non-sensitive messages reach the terminal."""


def need(ok, message):
    if not ok:
        raise Stop(message)


def note(message):
    print(message, flush=True)


def run(*args, cwd=None, timeout=60, missing=False, error="Docker 命令未成功"):
    """Run a Docker operation without a shell or relaying sensitive stdout/stderr."""
    env = {
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "HOME": "/root" if os.geteuid() == 0 else str(Path.home()),
        "LC_ALL": "C.UTF-8",
        "COMPOSE_REMOVE_ORPHANS": "false",
        "COMPOSE_ANSI": "never",
        "DOCKER_BUILDKIT": "1",
    }
    try:
        result = subprocess.run(
            ["docker", *args],
            cwd=cwd,
            env=env,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
            text=True,
            errors="replace",
        )
    except (OSError, subprocess.TimeoutExpired):
        raise Stop(error + "（命令不可用或超时）") from None
    if result.returncode:
        if missing and re.search(
            r"No such (image|object|container|volume|network)\b|\bnetwork [\w.-]+ not found\b",
            result.stderr,
            re.I,
        ):
            return ""
        if "no space left on device" in result.stderr.lower():
            raise Stop("Docker 磁盘空间不足")
        if "out of memory" in result.stderr.lower():
            raise Stop("Docker 内存不足")
        reasons = (
            ("permission denied", "文件权限不足"),
            ("read-only file system", "目录只读"),
            ("unknown flag", "命令选项不兼容"),
            ("no such file", "路径不存在"),
            ("modulenotfounderror", "缺少程序依赖"),
            ("executable file not found", "缺少运行程序"),
            ("operation not permitted", "系统权限限制"),
            ("address already in use", "网络地址或端口已占用"),
            ("no such image", "镜像不存在"),
            ("assertionerror", "数据保护检查未通过"),
            ("no such network", "网络未就绪"),
            ("invalid mount config", "卷挂载配置无效"),
            ("conflict", "容器或网络已存在"),
        )
        why = next(
            (reason for key, reason in reasons if key in result.stderr.lower()), "请检查服务配置"
        )
        line = re.search(r'File "<string>", line (\d{1,4})', result.stderr)
        detail = f" · 第 {line[1]} 行" if line else ""
        raise Stop(f"{error} · {why}（退出码 {result.returncode}{detail}）")
    return result.stdout.strip()


def inspect(kind, name, optional=False):
    result = run(
        kind, "inspect", name, missing=optional, error=f"未找到{kind}，请检查部署名称及 Docker 权限"
    )
    return json.loads(result)[0] if result else None


def available():
    mem = Path("/proc/meminfo").read_text()
    return int(re.search(r"^MemAvailable:\s+(\d+)", mem, re.M)[1]) // 1024


def memory(required):
    amount = available()
    need(amount >= required, f"仅剩 {amount} MiB 可用内存，保留给已有服务，已停止安装")


def protected():
    """Snapshot only names, stable IDs, restarts and health. No inspection of OJ data."""
    names = [
        name
        for name in run("ps", "-a", "--format", "{{.Names}}").splitlines()
        if name.startswith("oj-")
    ]
    if not names:
        return {}
    rows = run(
        "inspect",
        "--format",
        "{{.Name}} {{.Id}} {{.RestartCount}} {{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}",
        *names,
    )
    result = {}
    for row in rows.splitlines():
        name, ident, restarts, status = row.split()
        need(status in ("healthy", "running"), "OJ 服务正在启动或健康检查异常，优先保护 OJ")
        result[name] = (ident, restarts)
    need(len(result) == len(names), "OJ 状态读取不完整")
    return result


def guard(snapshot, minimum=576):
    memory(minimum)
    need(snapshot == protected(), "OJ 运行状态发生变化，停止此次升级")


def cleanup(project):
    before = shutil.disk_usage(ROOT).free
    # Never remove a tagged image, parent layer, running workload or persistent volume.
    dangling = run(
        "image",
        "ls",
        "-q",
        "--no-trunc",
        "--filter",
        "dangling=true",
        "--filter",
        "label=com.docker.compose.project=" + project,
        "--filter",
        "label=com.docker.compose.service=console",
    )
    count = 0
    for image in set(dangling.splitlines()):
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
            continue
        try:
            item = inspect("image", image)
            if (
                item.get("RepoTags")
                or item.get("RepoDigests")
                or run("ps", "-aq", "--filter", "ancestor=" + image)
            ):
                continue
            run("image", "rm", "--no-prune", image)
            count += 1
        except Stop:
            continue
    diff = max(0, shutil.disk_usage(ROOT).free - before)
    note(f"清理完成 · 财宝悬空镜像 {count} 个 · 磁盘可用量增加 {diff / MIB:.1f} MiB")


def atomic(path, value):
    temp = path.with_suffix(".new")
    temp.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    temp.chmod(0o600)
    temp.replace(path)


def label(obj, key):
    return (obj["Config"].get("Labels") or {}).get("com.docker.compose." + key, "")


def data_volume(config, project):
    console = config["services"]["console"]
    storage = [
        v
        for v in console.get("volumes", [])
        if v["target"] == "/app/data" and v["type"] == "volume" and not v.get("read_only")
    ]
    need(len(storage) == 1, "需要唯一可写的财宝数据卷 /app/data")
    volume = storage[0]["source"]
    return config["volumes"][volume].get("name") or project + "_" + volume


def compose_patch(config, app_image, qq_image):
    console = config["services"]["console"]
    need(not console.get("network_mode") and console.get("networks"), "财宝需要 Compose 网络")
    need(
        "qq1" not in config["services"]
        and NETWORK not in config.get("networks", {})
        and not set(VOLUMES).intersection(config.get("volumes", {})),
        "检测到已有 QQ 服务配置，请沿用其原管理方式",
    )
    networks = dict(console["networks"])
    networks[NETWORK] = None
    return {
        "services": {
            "console": {
                "image": app_image,
                "environment": {
                    "CAIBAO_QQ_COUNT": "1",
                    "CAIBAO_QQ_FRIENDS": "1",
                    "CAIBAO_QQ_ON_DEMAND": "1",
                    "NAPCAT_WEBUI_URLS": "",
                    "NAPCAT_WEBUI_TOKEN": "",
                    "NAPCAT_REVERSE_URL": "",
                },
                "volumes": [f"{PAIR}:/run/caibao/qq1"],
                "networks": networks,
            },
            "qq1": {
                "image": qq_image,
                "environment": {"CAIBAO_QQ_ON_DEMAND": "1"},
                "pull_policy": "never",
                "restart": "unless-stopped",
                "init": True,
                "networks": [NETWORK],
                "volumes": [f"{v}:{p}" + (":ro" if v == PAIR else "") for v, p in VOLUMES.items()],
                "security_opt": ["no-new-privileges:true"],
                "cap_drop": ["ALL"],
                "ulimits": {"core": 0},
                "shm_size": "128m",
                "pids_limit": 256,
                "cpus": 0.7,
                "cpu_shares": 128,
                "mem_limit": "640m",
                "memswap_limit": "832m",
                "oom_score_adj": 600,
                "stop_grace_period": "30s",
                "logging": {"driver": "none"},
                "healthcheck": {
                    "test": [
                        "CMD",
                        "/bin/bash",
                        "-c",
                        "[[ -f /dev/shm/caibao-standby && ! -e /run/caibao-slot/start-requested "
                        "&& ! -e /dev/shm/caibao-probe ]] || exec 3<>/dev/tcp/127.0.0.1/6099",
                    ],
                    "interval": "10s",
                    "timeout": "4s",
                    "start_period": "60s",
                    "retries": 9,
                },
            },
        },
        "networks": {NETWORK: {}},
        "volumes": {v: {} for v in VOLUMES},
    }


def prepare(context):
    """Extract only built, public application files. No dotfiles, databases or Docker socket."""
    source = Path(sys.argv[0]).resolve()
    if zipfile.is_zipfile(source):
        with zipfile.ZipFile(source) as archive:
            for name in archive.namelist():
                if name in {"__main__.py", "server_fetch.py", "LICENSE", "NOTICE.txt"}:
                    continue
                need(
                    re.fullmatch(
                        r"(app/[\w.]+\.py|web/dist/[\w./-]+|scripts/linux-qq/(Dockerfile|start\.sh|(launcher|friends)\.cjs|(windows|napcat)-groups\.mjs)|bridge/(package(-lock)?\.json|(worker|protocol|windows-login)\.cjs))",
                        name,
                    )
                    and ".." not in name,
                    "升级包结构无效",
                )
                target = context / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(name))
    else:
        src = Path(__file__).resolve().parents[1]
        for p in [
            *src.glob("app/*.py"),
            *src.glob("web/dist/**/*"),
            *src.glob("scripts/linux-qq/*"),
            src / "bridge/worker.cjs",
            src / "bridge/protocol.cjs",
            src / "bridge/windows-login.cjs",
            src / "bridge/package.json",
            src / "bridge/package-lock.json",
        ]:
            if p.is_file() and not p.is_symlink():
                dest = context / p.relative_to(src)
                dest.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(p, dest)
        for name in ("windows-groups.mjs", "napcat-groups.mjs"):
            shutil.copyfile(src / "scripts" / name, context / "scripts/linux-qq" / name)
    for item in context.rglob("*"):
        item.chmod(0o755 if item.is_dir() else 0o644)
    (context / "Dockerfile").write_text(CONSOLE_DOCKERFILE)
    need(
        (context / "web/dist/index.html").is_file()
        and f'version="{VERSION}"' in (context / "app/main.py").read_text(),
        "请使用对应版本预编译 Linux 更新包",
    )


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bundle_digest(context, base):
    digest = hashlib.sha256(base.encode())
    for file in sorted(context.rglob("*")):
        if file.is_file():
            digest.update(str(file.relative_to(context)).encode())
            digest.update(file.read_bytes())
    return digest.hexdigest()


def build(context, base, name):
    digest = bundle_digest(context, base)
    tag = name + ":" + VERSION + "-" + digest[:12]
    existing = inspect("image", tag, optional=True)
    if existing:
        need(
            existing["Config"].get("Labels", {}).get("club.aizc.caibao.bundle") == digest,
            "本地同名镜像不匹配，禁止覆盖",
        )
    else:
        run(
            "build",
            "--pull=false",
            "--network=none",
            "--build-arg",
            "BASE=" + base,
            "--tag",
            tag,
            "--label",
            "club.aizc.caibao.bundle=" + digest,
            ".",
            cwd=context,
            timeout=360,
            error="本地镜像构建失败，请检查 Docker Buildx、空间和本地基础镜像",
        )
    return tag


def upstream():
    if __package__:
        from . import server_fetch
    else:
        import server_fetch
    mirror = UPSTREAM.replace("ghcr.io/", "ghcr.nju.edu.cn/", 1)
    tag = "caibao-napcat-base:4.18.42-" + UPSTREAM_ID[7:19]
    for ref in (tag, UPSTREAM, mirror):
        image = inspect("image", ref, optional=True)
        if image:
            note("复用本机 QQ 镜像，正在核对内容摘要")
            break
    else:
        note("下载 Linux QQ 运行环境 · 南京大学镜像站和 GHCR · 支持断点续传")
        need(shutil.disk_usage(ROOT).free >= 2200 * MIB, "镜像下载目录需要至少 2.2 GiB 可用空间")
        try:
            server_fetch.load(ROOT / "cache", UPSTREAM, UPSTREAM_ID, tag, run, note)
        except server_fetch.Failed as exc:
            raise Stop(str(exc)) from None
        image = inspect("image", tag)
        ref = tag
    need(
        image["Id"] == UPSTREAM_ID and image["Architecture"] == "amd64" and image["Os"] == "linux",
        "QQ 镜像摘要或架构不匹配",
    )
    if ref != tag:
        run("tag", image["Id"], tag)
    return tag


def machine():
    data = run(
        "info", "--format", "{{.Architecture}}|{{.DockerRootDir}}|{{.MemoryLimit}}|{{.SwapLimit}}"
    )
    arch, path, ram, swap = data.split("|")
    need(arch in {"amd64", "x86_64"}, "当前更新包支持 Linux x86_64")
    need((ram, swap) == ("true", "true"), "Docker 无法落实内存或交换空间限制，已停止")
    disk = shutil.disk_usage(path).free // MIB
    note(f"Docker 磁盘可用 {disk} MiB · 主机内存可用 {available()} MiB")
    need(disk >= 5120, "Docker 磁盘可用空间不足 5 GiB")
    memory(1152)


def verify_base(config, live, project):
    console = config["services"]["console"]
    env = console.get("environment", {})
    original = live["Config"]
    running = dict(x.split("=", 1) for x in original["Env"] if "=" in x)
    need(
        console["image"] == original["Image"]
        and console["image"] in {f"caibao-console:{v}" for v in (*SUPPORTED, "local")},
        "财宝镜像与启动文件不符，已停止",
    )
    need(
        env.get("DATA_DIR") == "/app/data"
        and not env.get("DATABASE_URL")
        and not running.get("DATABASE_URL"),
        "仅支持财宝默认 SQLite 卷",
    )
    need(
        not env.get("NAPCAT_WEBUI_TOKEN")
        and env.get("CAIBAO_QQ_COUNT", "0") in ("", "0")
        and env.get("NAPCAT_WEBUI_URLS", "") in ("", "http://host.docker.internal:6099"),
        "已有独立 QQ 设置，请勿覆盖",
    )
    need(
        all((v or "") == running.get(k, "") for k, v in env.items()),
        "启动文件与当前环境不一致，请保留原 .env",
    )
    need(
        not any(
            running.get(k) and not env.get(k)
            for k in (
                "CAIBAO_KEY",
                "YUNQIAO_KEY",
                "PUBLIC_ORIGIN",
                "SECURE_COOKIE",
                "NAPCAT_WEBUI_TOKEN",
                "CAIBAO_QQ_COUNT",
            )
        ),
        "启动文件缺少运行中的配置，请核对 .env",
    )
    need(
        not console.get("privileged")
        and not console.get("volumes_from")
        and len(live["Mounts"]) == 1
        and len(console.get("volumes", [])) == 1,
        "当前部署有自定义挂载或权限，停止自动切换",
    )
    storage = live["Mounts"][0]
    need(
        storage.get("Destination") == "/app/data"
        and storage.get("RW")
        and storage.get("Name") == data_volume(config, project),
        "现有数据卷与启动配置不符",
    )
    actual = set(live["NetworkSettings"]["Networks"])
    expected = {config["networks"][n]["name"] for n in console["networks"]}
    need(actual == expected, "HTTPS 网络配置与当前容器不一致")


class Install:
    def __init__(self, project, *, restoring=False, version=VERSION):
        need(
            re.fullmatch(r"caibao(?:[-_][a-z0-9_-]+)?", project),
            "请指定以 caibao 命名的 Compose 项目",
        )
        self.project = project
        need(version in (*MANAGED, VERSION), "不支持的托管版本")
        self.version = version
        self.skip_backup = False
        self.home = ROOT / project / version
        self.state_file = self.home / "state.json"
        self.patch_file = self.home / OVERLAY
        self.console = project + "-console-1"
        self.https = project + "-https-1"
        self.qq = project + "-qq1-1"
        self.state = json.loads(self.state_file.read_text()) if self.state_file.exists() else {}
        # An unhealthy neighbour must stop a new deployment, but never block
        # restoring the old, smaller console.
        self.before = {} if restoring else protected()

    def compose(self, *args, original=False, **kwargs):
        files = list(self.state["files"])
        if not original:
            files.append(str(self.patch_file))
        flags = [arg for file in files for arg in ("-f", file)]
        return run("compose", "-p", self.project, *flags, *args, cwd=self.state["work"], **kwargs)

    def config(self, original=True):
        return json.loads(
            self.compose(
                "config",
                "--format",
                "json",
                original=original,
                error="无法加载原 Compose 配置，请核实 .env 和 Docker Compose v2",
            )
        )

    def update(self, **fields):
        self.state.update(fields)
        atomic(self.state_file, self.state)

    def check_files(self):
        for file, digest in self.state["sources"].items():
            need(fingerprint(Path(file)) == digest, "原 Compose 配置或 .env 已改动，停止自动操作")
        code = hashlib.sha256(json.dumps(self.config(), sort_keys=True).encode()).hexdigest()
        need(code == self.state["config"], "原 Compose 配置解析结果有变，停止自动操作")
        if self.state.get("overlay"):
            need(
                fingerprint(self.patch_file) == self.state["overlay"],
                "新增配置已改动，停止自动操作",
            )

    def discover(self):
        live = inspect("container", self.console)
        need(
            label(live, "project") == self.project
            and label(live, "service") == "console"
            and live["State"].get("Health", {}).get("Status") == "healthy",
            "需要原财宝后台运行且健康",
        )
        work = Path(label(live, "project.working_dir"))
        files = label(live, "project.config_files").split(",")
        need(
            work.is_absolute()
            and work.is_dir()
            and all(
                Path(s).is_absolute()
                and Path(s).is_file()
                and Path(s).resolve().parent == work.resolve()
                for s in files
            ),
            "找不到原 Compose 文件，保留运行中的服务",
        )
        need(
            not inspect("container", self.qq, optional=True), "发现原 QQ 容器，已停止，未修改其配置"
        )
        self.state = {"work": str(work), "files": files}
        config = self.config()
        need(config.get("name") == self.project, "原 Compose 项目名称不符")
        verify_base(config, live, self.project)
        if "https" in config["services"]:
            tls = inspect("container", self.https)
            need(
                label(tls, "project") == self.project
                and label(tls, "service") == "https"
                and tls["State"]["Running"],
                "HTTPS 入口未就绪",
            )
            run("exec", self.https, "nginx", "-t", error="原 HTTPS 配置未通过 nginx 检查")
        base = config["services"]["console"]["image"]
        need(inspect("image", base)["Id"] == live["Image"], "原镜像标签已变更，无法确保回滚")
        run(
            "exec",
            self.console,
            "python",
            "-c",
            f"from pathlib import Path; text=Path('/app/app/main.py').read_text(); assert any('version=\"'+v+'\"' in text for v in {SUPPORTED!r})",
            error="此升级工具仅适用于财宝 1.8.4 至 1.8.19 的原版 Compose 部署",
        )
        uid = run(
            "exec",
            self.console,
            "python",
            "-c",
            "import os; print(os.getuid())",
            error="P00 无法读取财宝运行身份",
        )
        need(re.fullmatch("[0-9]{1,10}", uid), "P00 财宝运行身份异常")
        files_and_env = [*files, str(work / ".env")]
        self.state.update(
            base=base,
            base_id=live["Image"],
            uid=int(uid),
            tls="https" in config["services"],
            volume=data_volume(config, self.project),
            sources={s: fingerprint(Path(s)) for s in files_and_env if Path(s).is_file()},
            config=hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
        )
        compose_patch(config, "preview", "preview")
        return config

    def stage(self, config):
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.update(phase="preparing")
        with tempfile.TemporaryDirectory() as d:
            context = Path(d)
            prepare(context)
            source = upstream()
            guard(self.before, 1050)
            note("校验组件并在本机构建 · 不下载 npm 或 Python 依赖")
            client_bundle = bundle_digest(context / "scripts/linux-qq", UPSTREAM_ID)
            qq_image = build(context / "scripts/linux-qq", source, "caibao-qq")
            app_image = build(context, self.state["base"], "caibao-console")
            index = fingerprint(context / "web/dist/index.html")
        guard(self.before, 1024)
        atomic(self.patch_file, compose_patch(config, app_image, qq_image))
        merged = self.config(original=False)
        need(
            data_volume(merged, self.project) == self.state["volume"]
            and merged["services"].get("https") == config["services"].get("https"),
            "合并配置改变了 HTTPS 入口或数据卷",
        )
        original = config["services"]["console"]
        patched = merged["services"]["console"]
        for field in ("ports", "command", "entrypoint", "user", "mem_limit", "read_only"):
            need(original.get(field) == patched.get(field), "合并配置改变了后台启动参数")
        need(
            set(patched["networks"]) == set(original["networks"]) | {NETWORK}
            and len(patched["volumes"]) == 2
            and patched["environment"]["CAIBAO_QQ_COUNT"] == "1",
            "合并配置无法保留原网络或配对卷",
        )
        qq = merged["services"]["qq1"]
        need(
            not qq.get("ports")
            and set(qq["networks"]) == {NETWORK}
            and not qq.get("privileged")
            and int(qq["mem_limit"]) == 640 * MIB
            and qq["logging"]["driver"] == "none",
            "QQ 隔离配置校验失败",
        )
        for kind, keys in (("volume", VOLUMES), ("network", [NETWORK])):
            for key in keys:
                name = merged[kind + "s"][key]["name"]
                item = inspect(kind, name, optional=True)
                if item is not None:
                    tags = item.get("Labels") or {}
                    need(
                        tags.get("com.docker.compose.project") == self.project
                        and tags.get("com.docker.compose." + kind) == key,
                        "同名网络或卷不属于此项目",
                    )
                    need(
                        not run("ps", "-q", "--filter", kind + "=" + name),
                        "配对资源已被占用，请核实部署",
                    )
        self.update(
            overlay=fingerprint(self.patch_file),
            phase="staged",
            pair=merged["volumes"][PAIR]["name"],
            private=merged["networks"][NETWORK]["name"],
            app=app_image,
            qq=qq_image,
            client_bundle=client_bundle,
            index=index,
        )

    def isolated(self, code, *, user, network="none", prepare=False, error, timeout=50):
        # No Compose "run" overrides, production environment variables or database volume.
        volume = self.state["pair"]
        access = "rw" if prepare else "ro"
        caps = (
            ("--cap-add", "CHOWN", "--cap-add", "FOWNER", "--cap-add", "DAC_OVERRIDE")
            if prepare
            else ()
        )
        return run(
            "run",
            "--rm",
            "--pull=never",
            "--no-healthcheck",
            "--security-opt",
            "no-new-privileges:true",
            "--network",
            network,
            "--user",
            str(user),
            "--cap-drop",
            "ALL",
            *caps,
            "--read-only",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,size=32m",
            "--pids-limit",
            "64",
            "--memory",
            "192m",
            "--memory-swap",
            "224m",
            "--cpus",
            "0.45",
            "--oom-score-adj",
            "650",
            "--log-driver",
            "none",
            "--workdir",
            "/app",
            "--volume",
            f"{volume}:/run/caibao/qq1:{access}",
            "--env",
            "CAIBAO_QQ_COUNT=1",
            "--env",
            "DATA_DIR=/tmp/check",
            "--env",
            "CAIBAO_KEY=",
            "--env",
            "YUNQIAO_KEY=",
            "--env",
            "DATABASE_URL=",
            "--entrypoint",
            "python",
            self.state["app"],
            # The server image installs its pinned dependencies in PYTHONPATH
            # (/opt/packages). -E would hide them. Do not import user-site packages.
            "-sB",
            "-c",
            code,
            str(self.state["uid"]),
            timeout=timeout,
            error=error,
        )

    def pair(self):
        name = self.state["pair"]
        if not inspect("volume", name, optional=True):
            run(
                "volume",
                "create",
                "--label",
                "com.docker.compose.project=" + self.project,
                "--label",
                "com.docker.compose.volume=" + PAIR,
                name,
                error="P01 无法建立财宝配对卷",
            )
        volume = inspect("volume", name)
        labels = volume.get("Labels") or {}
        need(
            labels.get("com.docker.compose.project") == self.project
            and labels.get("com.docker.compose.volume") == PAIR
            and volume["Driver"] == "local"
            and not volume.get("Options")
            and not run("ps", "-q", "--filter", "volume=" + name),
            "P02 配对卷被其他容器使用或不是本项目的独立本地卷",
        )
        note("P03 初始化独立配对卷 · 不挂载业务数据库")
        ready = self.isolated(PAIR_INIT, user=0, prepare=True, error="P03 独立配对卷初始化失败")
        need(ready == "PAIR_READY", "P04 配对卷未确认")
        for uid in sorted({10001, self.state["uid"]}):
            reply = self.isolated(CHECK_KEY, user=uid, error=f"P05 配对密钥读取失败 · UID {uid}")
            need(reply == "PAIR_VALID", "P06 未确认配对密钥")
        note("配对卷已就绪 · 财宝和 QQ 均可读取")

    def verify_login(self):
        result = self.isolated(
            PROBE,
            user=self.state["uid"],
            network=self.state["private"],
            error="P08 独立扫码检查进程异常",
            timeout=240,
        )

        if result == "CAIBAO_PROBE=ONLINE":
            return "ONLINE"
        if result == "CAIBAO_PROBE=QR":
            return "QR"
        if result == "CAIBAO_PROBE=NOQR":
            raise Stop("P09 服务器 QQ 已配对，但未取得可用登录码，请核实出站网络和客户端状态")
        if result == "CAIBAO_PROBE=TOTP":
            raise Stop("P10 协议端启用了二次验证，请保留原授权")
        if result == "CAIBAO_PROBE=VERSION":
            raise Stop("P11 协议端版本不匹配")
        if result == "CAIBAO_PROBE=CONFIG":
            raise Stop("P12 扫码检查地址配置不匹配")
        if result == "CAIBAO_PROBE=PAIR":
            info = inspect("container", self.qq, optional=True)
            if info:
                state = info["State"]
                if state.get("OOMKilled"):
                    raise Stop("P13 QQ 容器因内存不足退出")
                if state.get("Restarting") or not state.get("Running"):
                    raise Stop("P14 QQ 启动失败，请检查 QQ 配置卷、会话卷与配对卷是否匹配")
                if state.get("Health", {}).get("Status") == "healthy":
                    raise Stop("P15 QQ 服务已启动，但内网连接或授权未成功")
            raise Stop("P16 QQ 管理服务未就绪，请检查容器和独立网络")
        raise Stop("P17 扫码检查结果无效")

    def up(self, service, original=False):
        self.compose(
            "up",
            "-d",
            "--no-deps",
            "--no-build",
            "--pull",
            "never",
            service,
            original=original,
            timeout=150,
            error="P07 服务器 QQ 启动失败"
            if service == "qq1"
            else "财宝后台启动失败，请检查 Docker Compose 版本和资源",
        )

    def wait(self, name, image):
        for _ in range(36):
            if self.state.get("phase") in ("probing", "switching"):
                guard(self.before)
            item = inspect("container", name, optional=True)
            if (
                item
                and item["Config"]["Image"] == image
                and item["State"].get("Health", {}).get("Status") == "healthy"
            ):
                return item
            time.sleep(2)
        raise Stop("财宝健康检查超时")

    def check_console(self, original=False, reload=False):
        image = self.state["base" if original else "app"]
        live = self.wait(self.console, image)
        need(
            any(
                v.get("Destination") == "/app/data" and v.get("Name") == self.state["volume"]
                for v in live["Mounts"]
            ),
            "运行中的数据卷与原卷不同",
        )
        if not original:
            need("CAIBAO_QQ_COUNT=1" in live["Config"]["Env"], "服务器账号未开启")
            cmd = (
                "import hashlib,urllib.request; "
                "page=urllib.request.urlopen('http://127.0.0.1:3000/',timeout=4).read(); "
                f"assert hashlib.sha256(page).hexdigest()=='{self.state['index']}'"
            )
            run("exec", self.console, "python", "-c", cmd, error="新版网页内容核验失败")
        if self.state["tls"]:
            if reload:
                run("exec", self.https, "nginx", "-t", error="HTTPS 配置检查失败")
                run("exec", self.https, "nginx", "-s", "reload", error="HTTPS 入口刷新失败")
            tls = inspect("container", self.https)
            self.wait(self.https, tls["Config"]["Image"])

    def previous(self):
        version = self.state.get("previous_version")
        if not version:
            for item in MANAGED:
                path = ROOT / self.project / item / "state.json"
                if path.is_file() and json.loads(path.read_text()).get("phase") == "active":
                    version = item
                    break
        need(version in MANAGED, "未找到原托管版本")
        old = Install(self.project, restoring=True, version=version)
        need(old.state.get("phase") == "active", "原托管后台状态不完整")
        old.check_files()
        if self.state.get("previous"):
            need(
                fingerprint(old.state_file) == self.state["previous"]
                and inspect("image", old.state["app"])["Id"] == self.state["previous_id"]
                and inspect("image", old.state["qq"])["Id"] == self.state["previous_qq_id"],
                "前一版本状态或回滚镜像已改变",
            )
        return old

    def online(self):
        result = run("exec", self.console, "python", "-c", ONLINE, error="在线账号核对失败")
        need(result == "-" or re.fullmatch("[0-9a-f]{64}", result), "在线账号检查返回异常")
        return result

    def verify_channel(self):
        for _ in range(16):
            state = run(
                "exec",
                self.qq,
                "python3",
                "-c",
                CHANNEL_CHECK,
                error="P19 好友或群服务通道检查异常",
            )
            if state in ("STANDBY", "CONNECTED"):
                return state
            guard(self.before)
            time.sleep(1)
        raise Stop("P19 好友或群服务通道未连接，请检查 QQ 组件与后台版本")

    def ensure_managed(self):
        """Check the running managed deployment without starting or re-pairing QQ."""
        self.check_files()
        self.check_console()
        config = self.config(original=False)
        ids = {}
        for service, name, image in (
            ("console", self.console, self.state["app"]),
            ("qq1", self.qq, self.state["qq"]),
        ):
            live = inspect("container", name)
            spec = config["services"][service]
            need(
                label(live, "project") == self.project
                and label(live, "service") == service
                and live["State"].get("Health", {}).get("Status") == "healthy"
                and live["Config"]["Image"] == image == spec["image"]
                and live["Image"] == inspect("image", image)["Id"]
                and not live["HostConfig"]["Privileged"],
                "托管服务或镜像与部署记录不一致",
            )
            mounts = {
                v["target"]: (config["volumes"][v["source"]]["name"], not v.get("read_only"))
                for v in spec["volumes"]
                if v["type"] == "volume"
            }
            actual = {m["Destination"]: (m.get("Name"), m["RW"]) for m in live["Mounts"]}
            networks = {config["networks"][key]["name"] for key in spec["networks"]}
            need(
                mounts == actual and networks == set(live["NetworkSettings"]["Networks"]),
                "托管服务网络或卷与部署记录不一致",
            )
            if service == "qq1":
                need(not live["HostConfig"]["PortBindings"], "QQ 服务端口意外对外开放")
                ids["qq"] = [live["Id"], live["RestartCount"]]
        if self.state["tls"]:
            tls = inspect("container", self.https)
            need(
                label(tls, "project") == self.project and label(tls, "service") == "https",
                "原 HTTPS 入口不匹配",
            )
            ids["https"] = [tls["Id"], tls["RestartCount"]]
        if self.version == VERSION:
            self.verify_channel()
        return ids

    def verify_database(self):
        if self.skip_backup:
            note("按指定选项跳过新备份 · 只读核验现有数据库和密钥")
        else:
            note("备份并验证 SQLite")
        run(
            "exec",
            self.console,
            "python",
            "-c",
            CHECK_DATABASE if self.skip_backup else BACKUP,
            timeout=150,
            error="财宝数据库或密钥检查失败",
        )

    def restore_console(self):
        old = self.previous()
        current = inspect("container", self.console, optional=True)
        if current:
            need(
                label(current, "project") == self.project
                and label(current, "service") == "console"
                and current["Config"]["Image"] in (self.state["app"], old.state["app"]),
                "财宝已经另外更新，停止回滚",
            )
        change_qq = self.state["qq"] != old.state["qq"]
        if change_qq:
            qq = inspect("container", self.qq, optional=True)
            if qq:
                need(
                    label(qq, "project") == self.project
                    and label(qq, "service") == "qq1"
                    and qq["Config"]["Image"] in (self.state["qq"], old.state["qq"]),
                    "QQ 组件已被其他部署更新，停止回滚",
                )
        self.update(phase="restoring")
        if change_qq:
            old.up("qq1")
            old.wait(old.qq, old.state["qq"])
        old.up("console")
        old.check_console(reload=True)
        self.update(phase="rolled-back")
        note(f"已回退至财宝 {old.version} · 保留 HTTPS、原配对及全部数据卷")

    def upgrade_console(self, old, ids):
        """Keep the original overlay immutable. Only replace QQ for the new native interface."""
        old_config = old.config(original=False)
        enabled = old_config["services"]["console"]["environment"].get("CAIBAO_QQ_FRIENDS") == "1"
        qq_image = old.state["qq"]
        previous_qq_id = inspect("container", self.qq)["Image"]
        previous_id = inspect("container", self.console)["Image"]
        with tempfile.TemporaryDirectory() as d:
            context = Path(d)
            prepare(context)
            guard(self.before, 1024)
            # A matching opt-in flag alone cannot verify the client implementation.
            client_bundle = bundle_digest(context / "scripts/linux-qq", UPSTREAM_ID)
            change_qq = not enabled or old.state.get("client_bundle") != client_bundle
            if change_qq:
                note("为已配对的 QQ 构建好友及群服务组件 · 保留原配置与登录资料")
                qq_image = build(context / "scripts/linux-qq", upstream(), "caibao-qq")
                guard(self.before, 960)
            note("本机构建财宝后台")
            app = build(context, old.state["app"], "caibao-console")
            index = fingerprint(context / "web/dist/index.html")
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        patch = json.loads(old.patch_file.read_text())
        for doc in (patch, old_config):
            doc["services"]["console"]["image"] = app
            doc["services"]["console"]["environment"]["CAIBAO_QQ_FRIENDS"] = "1"
            doc["services"]["qq1"]["image"] = qq_image
        atomic(self.patch_file, patch)
        self.state = dict(old.state)
        self.update(
            phase="staged",
            previous=fingerprint(old.state_file),
            previous_id=previous_id,
            previous_version=old.version,
            previous_qq_id=previous_qq_id,
            qq=qq_image,
            client_bundle=client_bundle,
            overlay=fingerprint(self.patch_file),
            app=app,
            index=index,
        )
        need(self.config(original=False) == old_config, "合并配置存在未预期的更改，已停止")
        self.check_files()
        need(self.previous().ensure_managed() == ids, "原托管服务发生变化，已停止")
        guard(self.before, 960)
        self.verify_database()
        online = self.online()
        guard(self.before, 960)
        self.update(phase="switching")
        try:
            if change_qq:
                note("更新财宝 QQ 客户端 · 保留原账号卷和 HTTPS")
                self.up("qq1")
                live = self.wait(self.qq, qq_image)
                ids["qq"] = [live["Id"], live["RestartCount"]]
                guard(self.before)
                if (
                    online == "-"
                    and run("exec", self.qq, "python3", "-c", CHANNEL_CHECK) != "STANDBY"
                ):
                    note("切换后台前检查已启动实例的真实登录码或在线身份")
                    result = self.verify_login()
                    note("已取得真实登录码" if result == "QR" else "已确认 QQ 在线")
                    guard(self.before)
            self.up("console")
            self.check_console(reload=True)
            if online != "-":
                note("等待原 QQ 在线身份重新核验")
                for attempt in range(180 if change_qq else 25):
                    if change_qq and attempt == 5:
                        note("如需重新登录，请在财宝账号管理中为原账号扫码确认，勿更换账号")
                    guard(self.before)
                    if self.online() == online:
                        break
                    time.sleep(2)
                else:
                    raise Stop("原 QQ 账号未重新连接")
            need(self.ensure_managed() == ids, "QQ 或 HTTPS 容器发生变化")
            guard(self.before)
            self.update(phase="active")
        except (Exception, KeyboardInterrupt):
            note("升级核验失败，回退财宝后台")
            self.restore_console()
            raise
        note(f"财宝 {VERSION} 更新成功 · 已保留财宝数据卷与原 HTTPS 入口")

    def rollback(self):
        self.check_files()
        if self.state.get("previous"):
            self.restore_console()
            return
        need(
            inspect("image", self.state["base"])["Id"] == self.state["base_id"],
            "原镜像已变更，无法安全回滚",
        )
        qq = inspect("container", self.qq, optional=True)
        if qq:
            need(
                label(qq, "project") == self.project
                and label(qq, "service") == "qq1"
                and qq["Config"]["Image"] == self.state.get("qq"),
                "发现其他 QQ 容器，停止回滚",
            )
            self.compose("stop", "qq1", timeout=85)
            self.compose("rm", "-f", "qq1")
        if self.state["phase"] in ("switching", "restoring", "active"):
            current = inspect("container", self.console, optional=True)
            if current:
                need(
                    current["Config"]["Image"] in (self.state["app"], self.state["base"]),
                    "财宝已经另外更新，停止回滚",
                )
            self.update(phase="restoring")
            self.up("console", original=True)
            self.check_console(original=True, reload=True)
        self.update(phase="rolled-back")
        note("已保留原财宝后台及所有数据卷 · 未执行数据库还原")

    def switch(self):
        self.check_files()
        need(inspect("image", self.state["base"])["Id"] == self.state["base_id"], "原镜像已变更")
        guard(self.before, 1000)
        note("预检服务器扫码 · 只读取登录状态，终端不会显示二维码和密钥")
        self.update(phase="probing")
        try:
            self.pair()
            guard(self.before, 1000)
            note("启动服务器 QQ · 检查配对与登录码")
            self.up("qq1")
            # The preflight signal is tmpfs-only. It never grants permission to
            # keep the client running before the first real login request.
            run("exec", self.qq, "touch", "/dev/shm/caibao-probe", error="P18 预检启动失败")
            result = self.verify_login()
            self.wait(self.qq, self.state["qq"])
            guard(self.before)
            if result == "QR":
                note("已确认真实登录码 · 结束临时取码，等待后台扫码请求")
                self.compose("stop", "qq1", timeout=85)
                self.up("qq1")
                self.wait(self.qq, self.state["qq"])
            else:
                note("已核实在线的个人 QQ · 保留连接")
            guard(self.before)
            self.verify_database()
            self.check_files()
            guard(self.before)
            self.update(phase="switching")
            note("切换财宝后台 · 当前网页连接会短暂中断")
            self.up("console")
            self.check_console(reload=True)
            self.verify_channel()
            guard(self.before)
            self.update(phase="active")
        except (Exception, KeyboardInterrupt):
            note("预检或升级未完成，撤回本次启动的服务")
            self.rollback()
            raise

    def execute(self, action, clean):
        phase = self.state.get("phase", "")
        if action == "rollback":
            need(phase in ("probing", "switching", "restoring", "active"), "没有待回滚的财宝服务")
            self.rollback()
            return
        note(f"运行中且健康检查正常的 OJ 服务 {len(self.before)} 个")
        if phase in ("switching", "probing", "restoring"):
            raise Stop("上次安装中断，请先运行同一更新包加 --rollback")
        if phase == "active":
            self.check_files()
            self.check_console()
            self.wait(self.qq, self.state["qq"])
            if self.state.get("previous"):
                self.previous()
            self.ensure_managed()
            guard(self.before)
            if clean:
                cleanup(self.project)
            note("当前版本已部署，保留现有 QQ 连接")
            return
        if any(
            (path := ROOT / self.project / v / "state.json").is_file()
            and json.loads(path.read_text()).get("phase") == "active"
            for v in MANAGED
        ):
            old = self.previous()
            ids = old.ensure_managed()
            machine()
            guard(self.before)
            if action == "check":
                note(f"财宝 {old.version} 已托管 QQ · 原版回滚路径已核验，升级时可能需要手机扫码")
                return
            if clean:
                cleanup(self.project)
            self.upgrade_console(old, ids)
            return
        config = self.discover()
        if clean:
            ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
            cleanup(self.project)
        machine()
        if action == "check":
            note("只读检查通过 · 未下载组件或重启服务")
            return
        self.stage(config)
        self.switch()
        note(
            f"成功 · 财宝 {VERSION} · 服务器 QQ 1 个 · OJ 原有 {len(self.before)} 个服务运行状态未变 · 可用内存 {available()} MiB"
        )
        note("刷新财宝网页后，进入「QQ 账号管理 → 扫码登录个人 QQ」，请在本人手机上确认登录。")


def main():
    parser = argparse.ArgumentParser(description="财宝现有 Linux Compose 部署升级工具")
    mode = parser.add_mutually_exclusive_group()
    for name, label_text in (
        ("check", "只读预检（默认）"),
        ("apply", "下载固定组件并启用服务器扫码"),
        ("rollback", "返回原部署并保留数据"),
    ):
        mode.add_argument(
            "--" + name, action="store_const", const=name, dest="mode", help=label_text
        )
    parser.add_argument(
        "--clean-cache", action="store_true", help="仅清理此项目未被使用且无标签的财宝后台镜像"
    )
    parser.add_argument(
        "--no-backup", action="store_true", help="跳过新数据库备份，仍只读核验 SQLite 和密钥"
    )
    parser.add_argument("--project", default="caibao", help="原 Compose 项目名")
    args = parser.parse_args()
    try:
        need(
            sys.platform == "linux" and os.geteuid() == 0,
            "请在 Linux 服务器中使用 sudo python3 运行",
        )
        import fcntl

        os.umask(0o077)
        need(not args.clean_cache or args.mode == "apply", "清理参数只可与 --apply 同用")
        # Prevent two terminal sessions from staging the same project at once.
        lock = os.open("/run/caibao-qq-install.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Stop("另一个终端正在升级财宝") from None
        need(not args.no_backup or args.mode == "apply", "跳过备份只可与 --apply 同用")
        install = Install(args.project, restoring=args.mode == "rollback")
        install.skip_backup = args.no_backup
        install.execute(args.mode or "check", args.clean_cache)
    except Stop as exc:
        note("停止 · " + str(exc))
        return 1
    except KeyboardInterrupt:
        note("操作已中止")
        return 130
    except Exception as exc:
        note(
            f"停止 · {type(exc).__name__}，请检查 Docker、文件权限与原配置。不要上传 .env 和登录资料。"
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
