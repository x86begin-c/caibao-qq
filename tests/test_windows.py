"""Windows package import, isolation and direct scan. Never execute any external program."""

import json
import stat
import threading
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import QQ, create, eventually, ok
from test_napcat import PATH, bind, online, poll
from test_onebot import connected

from app import hosted, napcat_client
from scripts import windows_desktop as desk
from scripts import windows_runtime as kit

pytest_plugins = ["test_napcat"]


def distribution(folder):
    # Parser-only, non-executable test bytes.
    content = {
        "index.js": b"fixture",
        "node.exe": b"MZ" + b"\x00" * 58 + (64).to_bytes(4, "little") + b"PE\0\0\x64\x86",
        "wrapper.node": b"non-executable",
        "package.json": b"{}",
        "config.json": b"{}",
        "win64/example.dll": b"fixture",
        "napcat/napcat.mjs": b"NAPCAT_WORKDIR NAPCAT_QQ_DATA_DIR",
        "napcat/static/web/index.html": b"fixture",
        "napcat/config/webui.json": b"private",
        "napcat/config/onebot11_12345678.json": b"private",
        "napcat/data/session": b"private",
        "napcat/plugins/external/index.js": b"private",
        "napcat/logs/qq.log": b"private",
        "napcat/.env": b"private",
        "nt_qq/user.db": b"private",
    }
    for key, body in content.items():
        p = folder / key
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body)
    return folder


def archive(folder, filename, extra=None):
    with zipfile.ZipFile(filename, "w") as z:
        for file in folder.rglob("*"):
            if file.is_file():
                z.write(file, "Windows/app/" + file.relative_to(folder).as_posix())
        if extra:
            z.writestr(extra, b"not welcome")
    return filename


@pytest.mark.parametrize("fmt", ["folder", "zip", "file"])
def test_import_separates_files_and_checks_integrity(tmp_path, fmt):
    original = distribution(tmp_path / "已有 安装" / "app")
    store = tmp_path / "财宝" / "运行包"
    source = {
        "folder": original.parent,
        "file": original / "node.exe",
        "zip": archive(original, tmp_path / kit.ARCHIVE),
    }[fmt]
    program = kit.install(source, store)
    assert program == kit.installed(store) == kit.install(source, store)
    assert (program / "napcat/static/web/index.html").is_file()
    assert (program / "win64/example.dll").is_file()
    assert not (program / "napcat/config").exists()
    assert (original / "napcat/config/webui.json").read_bytes() == b"private"
    assert all(p.read_bytes() != b"private" for p in program.rglob("*") if p.is_file())
    (program / "index.js").write_bytes(b"changed")
    with pytest.raises(kit.RuntimeIssue, match="变化"):
        kit.installed(store)


@pytest.mark.parametrize(
    "extra",
    [
        "../escape",
        "/absolute",
        r"C:\escape",
        r"Windows\app\..\escape",
        "Windows/app/napcat/prn.txt",
        "Windows/app/napcat/ok.bin:hidden",
        "Windows/app/napcat/end. /file",
        "Windows/app/NODE.exe",
    ],
)
def test_unsafe_filename_preserves_active_copy(tmp_path, extra):
    source = distribution(tmp_path / "source")
    store = tmp_path / "state"
    original = kit.install(source, store)
    bad = archive(source, tmp_path / "bad.zip", extra)
    with pytest.raises(kit.RuntimeIssue):
        kit.install(bad, store)
    assert kit.installed(store) == original and not (tmp_path / "escape").exists()
    assert not list(store.glob("stage-*"))


def test_zip_link_and_incompatible_or_partial_program(tmp_path, monkeypatch):
    source = distribution(tmp_path / "source")
    store = tmp_path / "runtime"
    link = zipfile.ZipInfo("Windows/app/napcat/out")
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    with pytest.raises(kit.RuntimeIssue, match="链接"):
        kit.install(archive(source, tmp_path / "test.zip", link), store)
    with monkeypatch.context() as m:
        m.setattr(kit, "MAX_UNPACKED", 42)
        with pytest.raises(kit.RuntimeIssue, match="大小限制"):
            kit.install(source, store)
    (source / "napcat/napcat.mjs").write_bytes(b"older release")
    with pytest.raises(kit.RuntimeIssue, match="独立 QQ"):
        kit.install(source, store)
    (source / "wrapper.node").unlink()
    with pytest.raises(kit.RuntimeIssue, match="wrapper.node"):
        kit.install(source, store)
    assert not kit.installed(store)


def test_discovery_requires_approval_once(tmp_path, monkeypatch):
    source = distribution(tmp_path / "外部安装" / "app")
    store = tmp_path / "runtime"
    monkeypatch.setenv("NAPCAT_HOME", str(source.parent))
    monkeypatch.setattr(desk, "ROOT", tmp_path)
    assert kit.discover(tmp_path) == source
    monkeypatch.setattr(desk.win, "ask", lambda *_, **kw: None)
    assert desk.select_runtime(store) is None and not store.exists()
    prompts = []
    monkeypatch.setattr(desk.win, "ask", lambda message, **kw: not prompts.append(message))
    zip_path = archive(source, tmp_path / kit.ARCHIVE)
    selected = desk.select_runtime(store)
    assert selected == kit.installed(store) == desk.select_runtime(store)
    assert len(prompts) == 1 and kit.checksum(zip_path) in prompts[0]
    assert "private" not in prompts[0]


@pytest.mark.parametrize("use_zip", [True, False])
def test_import_rechecks_the_approved_files_before_activation(tmp_path, monkeypatch, use_zip):
    folder = distribution(tmp_path / "原安装")
    store = tmp_path / "运行包"
    previous = kit.install(folder, store)
    source = archive(folder, tmp_path / kit.ARCHIVE) if use_zip else folder
    approved = kit.checksum(source) if use_zip else kit.fingerprint(folder)

    def prompt(message, **kwargs):
        assert approved in message
        (folder / "index.js").write_bytes(b"modified after confirmation")
        if use_zip:
            archive(folder, source)
        return True

    monkeypatch.setattr(desk.win, "ask", prompt)
    with pytest.raises(kit.RuntimeIssue, match="已更改"):
        desk.select_runtime(store, source)
    assert kit.installed(store) == previous and not list(store.glob("stage-*"))


def test_settings_do_not_clear_2fa_or_enable_sample_ports(tmp_path):
    work = tmp_path / "work"
    desk.write_settings(work, 16609, "a" * 64)
    cfg = work / "config"
    before = json.loads((cfg / "onebot11.json").read_text())
    assert not any(before["network"].values())
    (cfg / "onebot11.json").write_text('{"network":{"httpClients":[{"name":"existing"}]}}')
    (cfg / "webui.json").write_text(
        json.dumps(
            {
                "host": "::",
                "enable2FA": True,
                "autoLoginAccount": "1234567",
                "totpSecret": "existing",
            }
        )
    )
    desk.write_settings(work, 16609, "b" * 64)
    web = json.loads((cfg / "webui.json").read_text())
    assert web["host"] == "127.0.0.1" and web["port"] == 16609 and web["token"] == "b" * 64
    assert (
        web["enable2FA"]
        and web["totpSecret"] == "existing"
        and web["autoLoginAccount"] == "1234567"
    )
    assert "existing" in (cfg / "onebot11.json").read_text()
    (cfg / "webui.json").write_text("corrupt")
    with pytest.raises(ValueError):
        desk.write_settings(work, 16609, "c" * 64)
    assert (cfg / "webui.json").read_text() == "corrupt"


def test_windows_runtime_env_isolated(tmp_path, monkeypatch):
    keys = (
        "CAIBAO_KEY",
        "YUNQIAO_KEY",
        "DATABASE_URL",
        "NAPCAT_WEBUI_TOKEN",
        "NAPCAT_QUICK_PASSWORD",
        "GH_TOKEN",
        "NODE_OPTIONS",
        "NAPCAT_WEBUI_SECRET_KEY",
        "PYTHONPATH",
    )
    for key in keys:
        monkeypatch.setenv(key, "not-for-client")
    program = tmp_path / "program"
    env = desk.process_env(tmp_path / "own", tmp_path / "profile", 16609, program)
    assert not set(keys).intersection(env)
    assert env["NAPCAT_QQ_DATA_DIR"] == str(tmp_path / "profile")
    assert env["NAPCAT_WORKDIR"] == str(tmp_path / "own")
    assert env["NAPCAT_WEBUI_PREFERRED_PORT"] == "16609"


def test_windows_slot_ports_ownership_and_cleanup(tmp_path, monkeypatch):
    class Job:
        def __init__(self):
            self.started = []
            self.closed = False

        def attach(self, child):
            self.started.append(child)

        def close(self):
            self.closed = True

    def port(n):
        if n == 16610:
            raise OSError("busy")
        return desk.contextlib.nullcontext()

    launches = []

    def create(args, **opts):
        launches.append((args, opts))
        return SimpleNamespace(poll=lambda: None, wait=lambda timeout: None)

    monkeypatch.setattr(desk.win, "ProcessGroup", Job)
    monkeypatch.setattr(desk, "local_socket", port)
    monkeypatch.setattr(desk.subprocess, "CREATE_NO_WINDOW", 1, raising=False)
    monkeypatch.setattr(desk.subprocess, "Popen", create)
    console = desk.Desktop(tmp_path, 3, 3200)
    monkeypatch.setattr(hosted, "desktop", console.mode)
    hosted.initialize()
    program = tmp_path / "windows"
    console.start(program)
    assert len(console.group.started) == len(launches) == 2
    assert "16610" in console.issue(2)
    assert not console.issue(1)
    assert {a[1]["env"]["NAPCAT_WEBUI_PREFERRED_PORT"] for a in launches} == {"16609", "16611"}
    assert all(a == [str(program / "node.exe"), str(program / "index.js")] for a, _ in launches)
    assert all(o["stdout"] == o["stderr"] == desk.subprocess.DEVNULL for _, o in launches)
    assert len({hosted.access(n) for n in (1, 2, 3)}) == 3
    console.processes[1].poll = lambda: 9
    assert "停止" in console.issue(1)
    console.close()
    assert console.group.closed


def test_windows_port_stability_and_conflicts(tmp_path, monkeypatch):
    monkeypatch.delenv("PORT", raising=False)

    def choose(port):
        if port == 3000:
            raise OSError("busy")
        return port

    monkeypatch.setattr(desk, "local_socket", choose)
    assert desk.console_socket(tmp_path) == 31760
    monkeypatch.setattr(desk, "local_socket", lambda p: p)
    assert desk.console_socket(tmp_path) == 31760
    for invalid in ("16609", "0", "70000", "bad"):
        monkeypatch.setenv("PORT", invalid)
        with pytest.raises(kit.RuntimeIssue):
            desk.console_socket(tmp_path)


def test_windows_scan_no_web_upload_or_token(tmp_path, monkeypatch, admin, webui):
    desk_mode = hosted.Windows(tmp_path, 2, 31760, lambda n: "" if n == 1 else desk.MISSING)
    monkeypatch.setattr(hosted, "desktop", desk_mode)
    monkeypatch.setenv("NAPCAT_WEBUI_TOKEN", "ignore")
    monkeypatch.setenv("CAIBAO_QQ_COUNT", "3")
    hosted.initialize()
    assert napcat_client.sources() == ["http://127.0.0.1:16609", "http://127.0.0.1:16610"]
    webui.secret = hosted.access(1)
    rows = ok(admin.get(PATH + "instances"))
    assert len(rows) == 2 and all(r["windows"] and r["managed"] for r in rows)
    assert webui.secret not in str(rows) and "127.0.0.1" not in str(rows)
    assert admin.post(PATH + "start", json={"source": rows[1]["id"]}).status_code == 409
    assert not webui.calls
    payload = {"source": rows[0]["id"]}
    assert admin.post(PATH + "start", json={**payload, "access": "invalid"}).status_code == 400
    scan = ok(admin.post(PATH + "start", json=payload))["scan"]
    assert ok(poll(admin, scan))["phase"] == "qr"
    online(admin, webui, scan)
    assert ok(poll(admin, scan))["auto_connect"]
    ready = ok(bind(admin, scan))
    entry = webui.changes[0]["network"]["websocketClients"][-1]
    assert entry["url"] == f"ws://127.0.0.1:31760/onebot/{ready['account']}"
    with connected(admin, ready["account"], token=entry["token"]):
        assert ok(poll(admin, scan))["phase"] == "connected"
        assert ok(admin.post(PATH + "retention", json={"scan": scan, "enabled": True}))["enabled"]
    assert not (tmp_path / "qq3").exists()


def test_windows_package_pins_application_versions():
    root = Path(__file__).resolve().parents[1]
    lock = (root / "requirements-windows.txt").read_text()
    for entry in (root / "requirements.txt").read_text().splitlines():
        package, version = entry.split("==")
        assert f"{package.lower().split('[')[0]}=={version} --hash=sha256:" in lock
    for line in lock.splitlines()[1:]:
        assert len(line.split("--hash=sha256:")[1]) == 64


def test_windows_on_demand_setup_is_local_single_flight_and_managed(
    tmp_path, monkeypatch, admin, webui
):
    setup = PATH + "windows-setup"
    assert admin.post(setup, json={}).status_code == 409
    console = desk.Desktop(tmp_path, 1, 3000, needs_install=True)
    monkeypatch.setattr(hosted, "desktop", console.mode)
    hosted.initialize()
    webui.secret = hosted.access(1)

    def row():
        return ok(admin.get(PATH + "instances"))[0]

    initial = row()
    assert initial["setup_state"] == "available" and initial["managed"] and initial["windows"]
    assert not initial["saved"] and webui.secret not in str(initial)
    assert admin.post(setup, json={}).status_code == 403
    monkeypatch.setattr(admin._transport, "client", ("127.0.0.1", 43218))
    assert admin.post(setup, json={}).status_code == 403
    admin.headers["host"] = "127.0.0.1:3000"
    assert admin.post(setup, json={"program": "something.exe"}).status_code == 422
    assert admin.post(setup, json={"url": "https://invalid.test"}).status_code == 422
    assert admin.post(setup, json={}, headers={"Origin": "https://invalid.test"}).status_code == 403
    assert not webui.calls
    prompts, launches = [], []
    gate = threading.Event()

    def ask(text, *args, **kwargs):
        prompts.append(text)
        return gate.wait(5)

    def start(program):
        launches.append(program)
        console.processes[1] = SimpleNamespace(poll=lambda: None, wait=lambda timeout: None)

    program = tmp_path / ("program-" + desk.sources.WHALE.program)
    monkeypatch.setattr(desk.win, "ask", ask)
    monkeypatch.setattr(desk.sources, "prepare", lambda *args, **kwargs: program)
    monkeypatch.setattr(console, "start", start)
    assert ok(admin.post(setup, json={}))["state"] in {"confirming", "preparing"}
    eventually(lambda: prompts)
    assert ok(admin.post(setup, json={}))["state"] == "confirming"
    assert "许可" in prompts[0] and "NapCat" in prompts[0] and len(prompts) == 1
    assert not launches and row()["needs_install"]
    assert admin.post(PATH + "start", json={"source": initial["id"]}).status_code == 409
    gate.set()
    eventually(lambda: not row()["needs_install"])
    assert launches == [program] and not row()["issue"]
    assert admin.post(setup, json={}).status_code == 409
    assert row()["component"].startswith("QQ 9.9.31")
    scan = ok(admin.post(PATH + "start", json={"source": initial["id"], "expected_qq": QQ}))["scan"]
    assert ok(poll(admin, scan))["phase"] == "qr"
    webui.info["uin"] = "23456789"
    webui.state = {"isLogin": True, "loginPhase": "ready"}
    assert poll(admin, scan).status_code == 409
    assert not webui.changes and not ok(admin.get("/api/accounts"))
    console.close()


@pytest.mark.parametrize("case", ["declined", "failed", "already_installed", "closed"])
def test_windows_setup_fail_closed_and_reuse(tmp_path, monkeypatch, admin, case):
    console = desk.Desktop(tmp_path, 1, 3000, needs_install=True)
    monkeypatch.setattr(hosted, "desktop", console.mode)
    hosted.initialize()
    monkeypatch.setattr(admin._transport, "client", ("127.0.0.1", 43218))
    admin.headers["host"] = "127.0.0.1:3000"
    launches = []
    prompts = []
    program = tmp_path / "already-checked"

    def ask(*args, **kwargs):
        prompts.append(True)
        if case == "failed":
            raise kit.RuntimeIssue("private local file path")
        return False

    if case == "already_installed":
        monkeypatch.setattr(kit, "installed", lambda store: program)
    monkeypatch.setattr(desk.win, "ask", ask)
    monkeypatch.setattr(console, "start", launches.append)
    if case == "closed":
        console.close()
        console.complete_setup(program)
        assert launches == []
        return
    ok(admin.post(PATH + "windows-setup", json={}))
    if case == "already_installed":
        eventually(lambda: launches == [program])
        assert not prompts
    else:
        eventually(lambda: console.setup_state == case)
        row = ok(admin.get(PATH + "instances"))[0]
        assert row["setup_state"] == case and row["needs_install"]
        assert not launches and len(prompts) == 1 and "private" not in str(row)
    console.close()


def test_windows_first_launch_goes_directly_to_personal_qr_only_when_ready(
    tmp_path, monkeypatch, admin
):
    assert desk.launch_route(True) == "#/accounts?new=icalingua"
    for mode in [
        None,
        hosted.Windows(tmp_path, 1, 3000, lambda _: "", True),
        hosted.Windows(tmp_path, 1, 3000, lambda _: "busy"),
    ]:
        monkeypatch.setattr(hosted, "desktop", mode)
        assert desk.launch_route(False) == ""
    monkeypatch.setattr(hosted, "desktop", hosted.Windows(tmp_path, 1, 3000, lambda _: ""))
    assert desk.launch_route(False) == "#/accounts?new=1"
    create(admin)
    assert desk.launch_route(False) == ""


def test_local_login_template_only_displays_valid_account_and_masked_edit():
    import struct

    from scripts import windows_login as login

    layout = login.template("4294967295")
    assert "个人 QQ  ·  4294967295".encode("utf-16-le") in layout
    assert "财宝 · Icalingua++ 本机登录".encode("utf-16-le") in layout
    # One edit control, ES_PASSWORD is required. No default value.
    field = struct.pack("<HHHH", login.SECRET, 0xFFFF, 0x81, 0)
    assert layout.count(field) == 1
    offset = layout.index(field) - 16
    assert offset % 4 == 0 and struct.unpack_from("<I", layout, offset)[0] & 0x20
    for invalid in ["0", "9999", "12345\n", "12345\0", "012345", "4294967296", "not a number"]:
        with pytest.raises(ValueError):
            login.template(invalid)


def test_windows_setup_retains_progress_on_failure(tmp_path, monkeypatch, admin):
    console = desk.Desktop(tmp_path, 1, 3000, needs_install=True)
    monkeypatch.setattr(hosted, "desktop", console.mode)
    hosted.initialize()
    monkeypatch.setattr(admin._transport, "client", ("127.0.0.1", 43218))
    admin.headers["host"] = "127.0.0.1:3000"
    cache = tmp_path / desk.sources.PACKAGES
    cache.mkdir()
    stage = desk.sources.partial_path(cache, desk.sources.BASE)
    size = desk.sources.BASE.size
    first = (size * 3 + 9) // 10
    with stage.open("xb") as f:
        f.truncate(first)
    prompts = []
    started = threading.Event()
    proceed = threading.Event()
    stats = {"received": first, "resumed": first, "speed": 0, "size": size}

    def download(*args, **kwargs):
        kwargs["on_transfer"](stats)
        kwargs["on_progress"](30)
        started.set()
        proceed.wait(5)
        raise kit.RuntimeIssue("private local path")

    monkeypatch.setattr(desk.win, "ask", lambda text, **_: not prompts.append(text))
    monkeypatch.setattr(desk.sources, "prepare", download)
    try:
        ok(admin.post(PATH + "windows-setup", json={}))
        assert started.wait(5)
        item = ok(admin.get(PATH + "instances"))[0]
        assert item["setup_download"] == stats and item["setup_progress"] == 30
        assert item["setup_state"] == "installing"
        assert "已保留 30%" in prompts[0]
        assert ok(admin.post(PATH + "windows-setup", json={}))["state"] == "installing"
        assert len(prompts) == 1
        proceed.set()
        eventually(lambda: console.setup_state == "failed")
        failed = ok(admin.get(PATH + "instances"))[0]
        assert "已保留 30%" in failed["issue"] and "private" not in str(failed)
        assert stage.stat().st_size == first
    finally:
        proceed.set()
        console.close()


def test_managed_group_host_is_private_and_preserves_vendor_files(tmp_path, monkeypatch):
    from scripts import windows_sources as sources

    program = tmp_path / ("program-" + sources.WHALE.program)
    program.mkdir()
    (program / "index.js").write_text("unchanged", encoding="utf-8")
    launches = []

    class Group:
        def attach(self, child):
            pass

        def close(self):
            pass

    def start(args, **kwargs):
        launches.append((args, kwargs))
        return SimpleNamespace(poll=lambda: None, wait=lambda timeout: None)

    class Pipe:
        def __init__(self, process):
            self.process = process

        def close(self):
            self.closed = True

    monkeypatch.setattr(desk.win, "ProcessGroup", Group)
    monkeypatch.setattr(desk, "GroupPipe", Pipe)
    monkeypatch.setattr(desk, "local_socket", lambda n: desk.contextlib.nullcontext())
    monkeypatch.setattr(desk.subprocess, "CREATE_NO_WINDOW", 1, raising=False)
    monkeypatch.setattr(desk.subprocess, "Popen", start)
    console = desk.Desktop(tmp_path, 1, 3200, edition=sources.WHALE)
    monkeypatch.setattr(hosted, "desktop", console.mode)
    hosted.initialize()
    console.start(program)
    args, opts = launches[0]
    assert args == [str(program / "node.exe"), str(desk.ROOT / "scripts/windows-groups.mjs")]
    assert opts["stdin"] == opts["stdout"] == desk.subprocess.PIPE
    assert opts["stderr"] == desk.subprocess.DEVNULL and opts["cwd"] == program
    assert hosted.access(1) not in str(args) + str(opts["env"])
    assert (program / "index.js").read_text("utf-8") == "unchanged"
    assert not (console.mode.root / "qq1/work/plugins").exists()
    channel = console.mode.groups[1]
    assert channel.process == console.processes[1]
    console.close()
    assert channel.closed and not console.mode.groups
