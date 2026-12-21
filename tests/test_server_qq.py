"""Linux updater tests. No real containers, accounts, or host package cache are modified."""

import copy
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import server_qq as server

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux-only installer")


def test_cleanup_is_scoped_to_this_project_and_never_removes_in_use_images(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ROOT", tmp_path)
    free, used, tagged = ["sha256:" + c * 64 for c in "abc"]
    calls = []

    def run(*args, **kwargs):
        calls.append(args)
        if args[:2] == ("image", "ls"):
            assert "label=com.docker.compose.project=caibao" in args
            assert "label=com.docker.compose.service=console" in args
            assert "dangling=true" in args
            return "\n".join([used, tagged, free])
        if args[0] == "ps":
            return "container" if args[-1] == "ancestor=" + used else ""
        assert args == ("image", "rm", "--no-prune", free)

    monkeypatch.setattr(server, "run", run)
    monkeypatch.setattr(
        server, "inspect", lambda _, name: {"RepoTags": ["stable"] if name == tagged else []}
    )
    server.cleanup("caibao")
    assert calls.count(("image", "rm", "--no-prune", free)) == 1


def test_backup_is_consistent_and_not_overwritten(tmp_path, monkeypatch):
    monkeypatch.delenv("CAIBAO_KEY", raising=False)
    monkeypatch.delenv("YUNQIAO_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "master.key").write_text("test value")
    code = server.BACKUP.replace("Path('/app/data')", "Path.cwd()")
    mask = os.umask(0o077)
    try:
        with sqlite3.connect(tmp_path / "caibao.db") as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("create table t(id)")
            db.execute("insert into t values (1)")
            db.commit()
            exec(code, {})
            db.execute("insert into t values (2)")
            db.commit()
            exec(code, {})
        with sqlite3.connect(tmp_path / "backups/before-qq-1.8.19.sqlite3") as db:
            assert db.execute("select id from t").fetchall() == [(1,)]
    finally:
        os.umask(mask)


def test_native_profile_uses_existing_napcat_configuration():
    launcher = (Path(server.__file__).parent / "linux-qq/start.sh").read_text("utf-8")
    assert "export NAPCAT_QQ_DATA_DIR=/app/.config/QQ/caibao-client" in launcher
    assert "export NAPCAT_WORKDIR=/app/napcat\n" in launcher
    assert '[[ ! -L "$NAPCAT_QQ_DATA_DIR" ]]' in launcher


def test_no_sensitive_docker_output(monkeypatch):
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess([], 1, "do-not-disclose", "private error"),
    )
    with pytest.raises(server.Stop) as exc:
        server.run("ps")
    assert "private" not in str(exc.value)
    assert "do-not-disclose" not in str(exc.value)


@pytest.mark.parametrize(
    "message",
    [
        "Error response from daemon: network caibao_qq1_private not found",
        "Error response from daemon: get caibao_qq1_config: no such volume",
        "Error response from daemon: No such container: caibao-qq1-1",
    ],
)
def test_docker_discovery_handles_absent_resources(monkeypatch, message):
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: subprocess.CompletedProcess([], 1, "[]", message)
    )
    assert server.inspect("network", "caibao_qq1_private", optional=True) is None
    with pytest.raises(server.Stop):
        server.inspect("network", "caibao_qq1_private")


@pytest.fixture
def deployment(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ROOT", tmp_path / "state")
    monkeypatch.setattr(server, "available", lambda: 1408)
    snapshot = {"/oj-web": ("web", "0"), "/oj-api": ("api", "0")}
    monkeypatch.setattr(server, "protected", lambda: dict(snapshot))
    monkeypatch.setattr(server, "machine", lambda: server.memory(1152))
    monkeypatch.setattr(server, "upstream", lambda: "verified-base")
    monkeypatch.setattr(server, "build", lambda ctx, src, app: app + ":new")
    monkeypatch.setattr(server, "prepare", lambda ctx: None)
    monkeypatch.setattr(
        server, "fingerprint", lambda p: "safe-index" if p.name == "index.html" else p.read_text()
    )
    work = tmp_path / "caibao 1.8.4"
    work.mkdir()
    files = [work / "compose.yaml", work / "compose.override.yaml"]
    files[0].write_text("app")
    files[1].write_text("tls")
    console = "caibao-console-1"
    tls = "caibao-https-1"
    qq = "caibao-qq1-1"
    phase = {"probe": "QR", "calls": [], "action": "none", "snapshot": snapshot}
    labels = {
        "com.docker.compose.project": "caibao",
        "com.docker.compose.project.config_files": ",".join(map(str, files)),
        "com.docker.compose.project.working_dir": str(work),
    }

    def item(service, img, env):
        return {
            "Id": service + "-id",
            "RestartCount": 0,
            "HostConfig": {"Privileged": False, "PortBindings": {}},
            "Config": {
                "Image": img,
                "Labels": {**labels, "com.docker.compose.service": service},
                "Env": env,
            },
            "State": {"Running": True, "Health": {"Status": "healthy"}},
            "Image": "snapshot",
            "Mounts": [{"Destination": "/app/data", "Name": "original_data", "RW": True}],
            "NetworkSettings": {"Networks": {"caibao_edge": {}}},
        }

    cfg = {
        "name": "caibao",
        "services": {
            "console": {
                "image": "caibao-console:1.8.4",
                "networks": {"edge": None},
                "mem_limit": "469762048",
                "volumes": [{"type": "volume", "target": "/app/data", "source": "db"}],
                "environment": {
                    "DATA_DIR": "/app/data",
                    "SECURE_COOKIE": "1",
                    "CAIBAO_KEY": "private-test-value",
                },
            },
            "https": {"networks": {"edge": None}, "image": "nginx", "ports": [{"target": 443}]},
        },
        "volumes": {"db": {"name": "original_data"}},
        "networks": {"edge": {"name": "caibao_edge"}},
    }
    before = item(
        "console",
        cfg["services"]["console"]["image"],
        [k + "=" + v for k, v in cfg["services"]["console"]["environment"].items()],
    )
    active = {console: copy.deepcopy(before), tls: item("https", "nginx", [])}
    phase.update(active=active, config=cfg)

    pair = "caibao_qq1_pair"
    phase["volumes"] = {}
    phase["uid"] = "10001"

    def inspect(kind, name, optional=False):
        if kind == "volume":
            return phase["volumes"].get(name)
        if kind == "image":
            return {"Id": "snapshot"}
        if optional and name not in active:
            return None
        return active[name]

    def run(*args, **kwargs):
        phase["calls"].append(args)
        assert not any(s.startswith("oj-") for s in args)
        assert "down" not in args and "prune" not in args and "--remove-orphans" not in args
        if args[:2] == ("volume", "create"):
            assert args[-1] == pair
            assert "com.docker.compose.project=caibao" in args
            assert "com.docker.compose.volume=qq1_pair" in args
            phase["volumes"][pair] = {
                "Driver": "local",
                "Labels": {
                    "com.docker.compose.project": "caibao",
                    "com.docker.compose.volume": "qq1_pair",
                },
            }
            return pair
        if args[:3] == ("ps", "-q", "--filter"):
            return "busy" if phase["action"] == "busy" else ""
        if args[0] == "run":
            assert "--rm" in args and "--read-only" in args and "--pull=never" in args
            assert args[args.index("--cap-drop") + 1] == "ALL"
            assert args.count("--volume") == 1
            assert all(
                "original_data" not in arg and "private-test-value" not in arg for arg in args
            )
            assert "DATA_DIR=/tmp/check" in args and "CAIBAO_KEY=" in args
            expected = "caibao-console:next" if phase["action"] == "cold" else "caibao-console:new"
            assert args[-5:-2] == (expected, "-sB", "-c")
            code = args[-2]
            compile(code, "<check>", "exec")
            assert args[-1] == phase["uid"]
            net = args[args.index("--network") + 1]
            vol = args[args.index("--volume") + 1]
            user = args[args.index("--user") + 1]
            if code == server.PAIR_INIT:
                assert net == "none" and user == "0"
                assert vol == pair + ":/run/caibao/qq1:rw"
                assert set(args[i + 1] for i, n in enumerate(args) if n == "--cap-add") == {
                    "CHOWN",
                    "FOWNER",
                    "DAC_OVERRIDE",
                }
                return "PAIR_READY"
            assert "--cap-add" not in args and vol == pair + ":/run/caibao/qq1:ro"
            if code == server.CHECK_KEY:
                assert net == "none" and user in ("10001", phase["uid"])
                if phase["action"] == "unreadable":
                    raise server.Stop(kwargs["error"])
                return "PAIR_VALID"
            assert code == server.PROBE and net == "caibao_qq1_private" and qq in active
            assert user == phase["uid"]
            if phase["action"] == "pressure":
                monkeypatch.setattr(server, "available", lambda: 400)
            if phase["action"] == "restart":
                snapshot["/oj-api"] = ("api", "1")
            return "CAIBAO_PROBE=" + phase["probe"]
        if args[0] == "exec":
            if "os.getuid()" in args[-1]:
                return phase["uid"]
            if args[-1] == server.CHANNEL_CHECK:
                return "WAIT" if phase["action"] == "no-channel" else "CONNECTED"
            if args[-1] == server.ONLINE:
                if phase["action"] == "cold":
                    return "-"
                if phase["action"] == "lost" and active[console]["Config"]["Image"].endswith(
                    ":next"
                ):
                    return "-"
                return "b" * 64
            if args[-1] == server.BACKUP:
                assert phase["probe"] in {"QR", "ONLINE"}
            if phase["action"] == "fail-home" and "urlopen" in args[-1]:
                raise server.Stop("home")
            return ""
        assert args[0:3] == ("compose", "-p", "caibao")
        assert Path(kwargs["cwd"]) == work
        assert args[3:7] == ("-f", str(files[0]), "-f", str(files[1]))
        patched = args[7] == "-f"
        patch = json.loads(Path(args[8]).read_text()) if patched else {}
        cmd = args[9:] if patched else args[7:]
        if cmd[0] == "config":
            doc = copy.deepcopy(cfg)
            if patched:
                for section in ("volumes", "networks"):
                    for key in patch[section]:
                        doc[section][key] = {"name": "caibao_" + key}
                service = doc["services"]["console"]
                new = patch["services"]["console"]
                service["image"] = new["image"]
                service["environment"].update(new["environment"])
                service["networks"] = new["networks"]
                service["volumes"].append(
                    {"type": "volume", "target": "/run/caibao/qq1", "source": "qq1_pair"}
                )
                doc["services"]["qq1"] = patch["services"]["qq1"] | {
                    "mem_limit": str(640 * server.MIB),
                    "volumes": [
                        {
                            "type": "volume",
                            "target": target,
                            "source": key,
                            "read_only": key == server.PAIR,
                        }
                        for key, target in server.VOLUMES.items()
                    ],
                }
            return json.dumps(doc)
        if cmd[0] == "up":
            assert "--no-deps" in cmd and "--no-build" in cmd
            if cmd[-1] == "qq1":
                active[qq] = item("qq1", patch["services"]["qq1"]["image"], [])
                active[qq]["Mounts"] = [
                    {"Name": "caibao_" + key, "Destination": target, "RW": key != server.PAIR}
                    for key, target in server.VOLUMES.items()
                ]
                active[qq]["NetworkSettings"]["Networks"] = {"caibao_qq1_private": {}}
            else:
                assert cmd[-1] == "console"
                active[console] = (
                    item("console", patch["services"]["console"]["image"], ["CAIBAO_QQ_COUNT=1"])
                    if patched
                    else copy.deepcopy(before)
                )
                if patched:
                    active[console]["Mounts"].append(
                        {"Name": pair, "Destination": "/run/caibao/qq1", "RW": True}
                    )
                    active[console]["NetworkSettings"]["Networks"]["caibao_qq1_private"] = {}
        elif cmd[0] == "stop":
            assert cmd[-1] == "qq1"
        elif cmd[0] == "rm":
            assert cmd == ("rm", "-f", "qq1")
            del active[qq]
        else:
            pytest.fail("unexpected docker command")
        return ""

    monkeypatch.setattr(server, "inspect", inspect)
    monkeypatch.setattr(server, "run", run)
    return phase


@pytest.mark.parametrize("action", ["upgrade", "lost", "drift", "mount", "unhealthy"])
def test_upgrade_managed_preserves_qq_and_rolls_back_only_console(deployment, monkeypatch, action):
    old = server.Install("caibao", version=server.PREVIOUS)
    old.execute("apply", False)
    original = old.state_file.read_bytes()
    qq = deployment["active"]["caibao-qq1-1"]
    tls = deployment["active"]["caibao-https-1"]
    deployment["calls"].clear()
    deployment["action"] = action
    monkeypatch.setattr(server.time, "sleep", lambda _: None)
    monkeypatch.setattr(server, "build", lambda ctx, src, app: app + ":next")
    monkeypatch.setattr(server, "upstream", lambda: pytest.fail("QQ must not be rebuilt"))
    install = server.Install("caibao")
    if action == "drift":
        old.patch_file.write_text("{}")
    if action == "mount":
        qq["Mounts"][0]["Name"] = "other"
    if action == "unhealthy":
        qq["State"]["Health"]["Status"] = "unhealthy"
    if action in ("drift", "mount", "unhealthy"):
        with pytest.raises(server.Stop):
            install.execute("apply", False)
        assert not any("up" in cmd for cmd in deployment["calls"])
        return
    install.execute("check", False)
    assert not install.state_file.exists()
    if action == "lost":
        with pytest.raises(server.Stop, match="未重新连接"):
            install.execute("apply", False)
    else:
        install.execute("apply", False)
        assert install.state["phase"] == "active"
        assert deployment["active"]["caibao-console-1"]["Config"]["Image"] == "caibao-console:next"
        server.Install("caibao").execute("check", False)
        server.Install("caibao", restoring=True).execute("rollback", False)
    assert old.state_file.read_bytes() == original
    assert deployment["active"]["caibao-console-1"]["Config"]["Image"] == old.state["app"]
    assert deployment["active"]["caibao-qq1-1"] is qq
    assert deployment["active"]["caibao-https-1"] is tls
    assert not any(cmd[-1] == "qq1" for cmd in deployment["calls"])
    assert server.Install("caibao").state["phase"] == "rolled-back"


def test_success_no_secrets_repeat_and_rollback(deployment, capsys):
    deploy = server.Install("caibao")
    deploy.execute("apply", False)
    assert deploy.state["phase"] == "active"
    assert "private-test-value" not in capsys.readouterr().out
    assert "private-test-value" not in deploy.state_file.read_text() + deploy.patch_file.read_text()
    old = len(deployment["calls"])
    server.Install("caibao").execute("apply", False)
    assert not any("up" in cmd for cmd in deployment["calls"][old:])
    server.Install("caibao").execute("rollback", False)
    assert "caibao-qq1-1" not in deployment["active"]
    assert deployment["active"]["caibao-console-1"]["Config"]["Image"] == "caibao-console:1.8.4"


@pytest.mark.parametrize("phase", ["QR", "ONLINE"])
def test_probe_never_inherits_console_static_ip_and_only_new_slot_waits(deployment, phase):
    deployment["probe"] = phase
    deployment["config"]["services"]["console"]["networks"]["edge"] = {"ipv4_address": "192.0.2.2"}
    deploy = server.Install("caibao")
    deploy.execute("apply", False)
    calls = deployment["calls"]
    assert not any(c[0] == "compose" and "run" in c for c in calls)
    (probe,) = [c for c in calls if server.PROBE in c]
    assert probe[0] == "run" and "192.0.2.2" not in str(probe)
    assert probe[probe.index("--network") + 1] == "caibao_qq1_private"
    assert probe[probe.index("--memory-swap") + 1] == "224m"
    assert ("exec", "caibao-qq1-1", "touch", "/dev/shm/caibao-probe") in calls
    assert len([c for c in calls if "stop" in c and c[-1] == "qq1"]) == (phase == "QR")
    patch = json.loads(deploy.patch_file.read_text())["services"]
    assert all(v["environment"]["CAIBAO_QQ_ON_DEMAND"] == "1" for v in patch.values())
    assert patch["console"]["networks"]["edge"]["ipv4_address"] == "192.0.2.2"
    assert not patch["qq1"].get("ports")
    assert all("docker.sock" not in str(v) for v in patch.values())


@pytest.mark.parametrize(
    "error, expected",
    [
        ("unknown flag: --pull", "命令选项不兼容"),
        ("Address already in use", "网络地址或端口已占用"),
    ],
)
def test_compose_errors_are_not_reported_as_volume_permissions(monkeypatch, error, expected):
    result = subprocess.CompletedProcess([], 16, "", error + " secret")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: result)
    with pytest.raises(server.Stop, match=expected) as exc:
        server.run("compose", "run")
    assert "secret" not in str(exc.value) and "权限不足" not in str(exc.value)


def test_probe_uses_image_pythonpath_for_vendor_packages(deployment, tmp_path):
    server.Install("caibao").execute("apply", False)
    (probe,) = [c for c in deployment["calls"] if server.PROBE in c]
    flag = probe[probe.index("-c") - 1]
    packages = tmp_path / "packages"
    packages.mkdir()
    (packages / "caibao_probe_dependency.py").write_text("ready = True\n", encoding="utf-8")
    script = "import caibao_probe_dependency as d, sys; assert d.ready and sys.flags.no_user_site"
    subprocess.run(
        [sys.executable, flag, "-c", script],
        env={**os.environ, "PYTHONPATH": str(packages)},
        cwd=tmp_path,
        check=True,
    )


@pytest.mark.parametrize("cause", ("NOQR", "PAIR", "pressure", "restart", "fail-home"))
def test_failed_preflight_or_switch_unwinds(deployment, cause):
    if cause in ("NOQR", "PAIR"):
        deployment["probe"] = cause
    else:
        deployment["action"] = cause
    with pytest.raises(server.Stop):
        server.Install("caibao").execute("apply", False)
    assert "caibao-qq1-1" not in deployment["active"]
    assert deployment["active"]["caibao-console-1"]["Config"]["Image"] == "caibao-console:1.8.4"
    switches = [cmd for cmd in deployment["calls"] if "up" in cmd and cmd[-1] == "console"]
    assert len(switches) == (2 if cause == "fail-home" else 0)


def test_unhealthy_neighbor_blocks_install_but_allows_recovery(deployment, monkeypatch):
    deploy = server.Install("caibao")
    deploy.execute("apply", False)

    def unhealthy():
        raise server.Stop("OJ")

    monkeypatch.setattr(server, "protected", unhealthy)
    with pytest.raises(server.Stop, match="OJ"):
        server.Install("caibao")
    server.Install("caibao", restoring=True).execute("rollback", False)
    assert "caibao-qq1-1" not in deployment["active"]
    assert deployment["active"]["caibao-console-1"]["Config"]["Image"] == "caibao-console:1.8.4"


def test_refuse_changed_key_or_wrong_volume(deployment):
    env = deployment["config"]["services"]["console"]["environment"]
    env["CAIBAO_KEY"] = "replaced"
    with pytest.raises(server.Stop, match="环境不一致"):
        server.Install("caibao").execute("check", False)
    env["CAIBAO_KEY"] = "private-test-value"
    deployment["config"]["volumes"]["db"]["name"] = "other_data"
    with pytest.raises(server.Stop, match="数据卷"):
        server.Install("caibao").execute("check", False)


@pytest.mark.skipif(not shutil.which("docker"), reason="Docker Compose is optional")
def test_real_compose_merge(tmp_path):
    if subprocess.run(["docker", "compose", "version"], capture_output=True).returncode:
        pytest.skip("No Compose v2")
    files = [str(Path(__file__).resolve().parents[1] / "compose.yaml"), str(tmp_path / "edge.json")]
    Path(files[1]).write_text(
        json.dumps(
            {
                "networks": {"edge": {}},
                "services": {
                    "console": {"networks": ["edge"], "mem_limit": "448m"},
                    "https": {
                        "image": "nginx",
                        "networks": ["edge"],
                        "ports": ["127.0.0.1:8443:443"],
                    },
                },
            }
        )
    )

    def render(paths):
        args = [x for p in paths for x in ("-f", p)]
        return json.loads(
            server.run("compose", "-p", "caibao", *args, "config", "--format", "json")
        )

    base = render(files)
    overlay = tmp_path / "upgrade.json"
    server.atomic(overlay, server.compose_patch(base, "caibao-console:new", "caibao-qq:new"))
    merged = render([*files, str(overlay)])
    assert merged["services"]["https"] == base["services"]["https"]
    assert server.data_volume(merged, "caibao") == server.data_volume(base, "caibao")
    assert merged["services"]["console"]["networks"] == {"edge": None, "qq1_private": None}
    qq = merged["services"]["qq1"]
    assert qq["networks"] == {"qq1_private": None} and not qq.get("ports")
    assert int(qq["mem_limit"]) == 640 * server.MIB
    assert next(v for v in qq["volumes"] if v["source"] == "qq1_pair")["read_only"]


def test_pair_volume_can_be_reused_with_custom_console_uid(deployment):
    deployment["uid"] = "10002"
    deploy = server.Install("caibao")
    deploy.execute("apply", False)
    deploy.execute("rollback", False)
    server.Install("caibao").execute("apply", False)
    created = [c for c in deployment["calls"] if c[:2] == ("volume", "create")]
    assert len(created) == 1
    users = [c[c.index("--user") + 1] for c in deployment["calls"] if server.CHECK_KEY in c]
    assert users == ["10001", "10002"] * 2


@pytest.mark.parametrize("cause", ("occupied", "remote", "other", "bind", "unreadable"))
def test_protect_non_project_volumes_and_stop_before_qq(deployment, cause):
    labels = {"com.docker.compose.project": "caibao", "com.docker.compose.volume": "qq1_pair"}
    volume = {"Driver": "local", "Labels": labels}
    deployment["volumes"]["caibao_qq1_pair"] = volume
    if cause == "other":
        labels["com.docker.compose.project"] = "other"
    if cause == "occupied":
        deployment["action"] = "busy"
    if cause == "remote":
        volume["Driver"] = "remote"
    if cause == "bind":
        volume["Options"] = {"type": "none", "o": "bind", "device": "/tmp/test"}
    if cause == "unreadable":
        deployment["action"] = "unreadable"
    with pytest.raises(server.Stop):
        server.Install("caibao").execute("apply", False)
    assert not any("up" in cmd for cmd in deployment["calls"])
    if cause != "unreadable":
        assert not any(server.PAIR_INIT in cmd for cmd in deployment["calls"])


def test_pairing_key_preserved_and_malformed_files_untouched(tmp_path, monkeypatch, capsys):
    from app import hosted

    monkeypatch.setenv("CAIBAO_QQ_COUNT", "1")
    monkeypatch.setattr(hosted, "ROOT", tmp_path)
    monkeypatch.setattr(hosted, "desktop", None)
    slot = tmp_path / "qq1"
    slot.mkdir()
    key = slot / "webui-key"
    monkeypatch.setattr(sys, "argv", ["-c", "10001"])
    ownership = []
    monkeypatch.setattr(os, "chown", lambda p, u, g, **k: ownership.append((p, u, g)))
    code = server.PAIR_INIT.replace("'/run/caibao/qq1'", repr(str(slot)))
    mask = os.umask(0o077)
    try:
        exec(code, {})
        assert ownership == [(key, 10001, 10001), (slot, 10001, 10001)]
        assert key.stat().st_mode & 0o777 == 0o600 and slot.stat().st_mode & 0o777 == 0o700
        initial = key.read_bytes()
        assert len(initial) == 64
        exec(code, {})
        exec(server.CHECK_KEY, {})
        assert key.read_bytes() == initial
        assert capsys.readouterr().out.splitlines() == ["PAIR_READY", "PAIR_READY", "PAIR_VALID"]
        key.write_bytes(b"invalid")
        with pytest.raises(AssertionError):
            exec(code, {})
        assert key.read_bytes() == b"invalid"
        key.unlink()
        external = tmp_path / "external"
        external.write_bytes(initial)
        key.symlink_to(external)
        with pytest.raises(AssertionError):
            exec(code, {})
        assert external.read_bytes() == initial and key.is_symlink()
        key.unlink()
        (slot / "unrelated").touch()
        with pytest.raises(AssertionError):
            exec(code, {})
        assert not key.exists()
    finally:
        os.umask(mask)


def test_pair_failure_reports_only_stage_and_type(monkeypatch):
    result = subprocess.CompletedProcess(
        [], 1, "sensitive", 'File "<string>", line 23, in <module>\nPermission denied: sensitive'
    )
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: result)
    with pytest.raises(server.Stop) as exc:
        server.run("run", error="P03")
    assert "P03" in str(exc.value) and "第 23 行" in str(exc.value)
    assert "文件权限不足" in str(exc.value) and "sensitive" not in str(exc.value)


@pytest.mark.parametrize("bad_channel", [False, True])
@pytest.mark.parametrize("old_mode", ["legacy", "v188", "changed"])
def test_install_friend_channel_updates_qq_retains_pair_and_rolls_back(
    deployment, monkeypatch, bad_channel, old_mode
):
    old = server.Install("caibao", version=server.PREVIOUS)
    old.execute("apply", False)
    # A 1.8.7 overlay has neither the client channel nor its opt-in flag.
    patch = json.loads(old.patch_file.read_text())
    if old_mode == "legacy":
        del patch["services"]["console"]["environment"]["CAIBAO_QQ_FRIENDS"]
    elif old_mode == "v188":
        # The old overlay had the flag but did not record its component digest.
        del old.state["client_bundle"]
    else:
        old.update(client_bundle="different")
    server.atomic(old.patch_file, patch)
    old.update(overlay=server.fingerprint(old.patch_file))
    active = deployment["active"]
    original = old.state_file.read_bytes()
    mounts = active[old.qq]["Mounts"]
    tls = active[old.https]
    deployment["calls"].clear()
    monkeypatch.setattr(server.time, "sleep", lambda _: None)
    monkeypatch.setattr(server, "build", lambda ctx, src, app: app + ":next")
    install = server.Install("caibao")
    install.skip_backup = True
    if bad_channel:
        deployment["action"] = "no-channel"
        with pytest.raises(server.Stop, match="P19"):
            install.execute("apply", False)
    else:
        deployment["action"] = "cold"
        install.execute("apply", False)
        assert any(server.PROBE in args for args in deployment["calls"])
        assert active[old.qq]["Config"]["Image"] == "caibao-qq:next"
        assert active[old.qq]["Mounts"] == mounts
        server.Install("caibao", restoring=True).execute("rollback", False)
    assert not any(server.BACKUP in args for args in deployment["calls"])
    assert any(server.CHECK_DATABASE in args for args in deployment["calls"])
    assert old.state_file.read_bytes() == original
    assert active[old.qq]["Mounts"] == mounts and active[old.https] is tls
    for name, key in ((old.console, "app"), (old.qq, "qq")):
        assert active[name]["Config"]["Image"] == old.state[key]
    assert server.Install("caibao").state["phase"] == "rolled-back"


def test_server_payload_includes_private_group_host_and_checks_both_sockets(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(sys, "argv", [server.__file__])
    server.prepare(tmp_path)
    folder = tmp_path / "scripts/linux-qq"
    for name in ("windows-groups.mjs", "napcat-groups.mjs"):
        assert (folder / name).read_bytes() == (Path(server.__file__).parent / name).read_bytes()
    proc = tmp_path / "sockets"
    code = server.CHANNEL_CHECK.replace("/proc/net/unix", str(proc)).replace(
        "/dev/shm/caibao-standby", str(tmp_path / "standby")
    )
    proc.write_text(
        "0: 2 0 0 1 03 9 /private/qq1/friends.sock\n0: 2 0 0 1 01 8 /private/qq1/groups.sock\n"
    )
    exec(code, {})
    assert capsys.readouterr().out.strip() == "WAIT"
    proc.write_text(proc.read_text().replace("01 8", "03 8"))
    exec(code, {})
    assert capsys.readouterr().out.strip() == "CONNECTED"
