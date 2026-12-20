"""Linux updater tests. No real containers, accounts, or host package cache are modified."""

import copy
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from scripts import server_qq as server

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux-only installer")


def test_cache_only_old_regular_debs(tmp_path):
    old = time.time() - 20 * 86400
    for file in ("lock", "old.deb", "recent.deb", "another.txt", "keep.db", "linked.deb"):
        path = tmp_path / file
        path.write_bytes(b"payload")
        if file != "recent.deb":
            os.utime(path, (old, old))
    (tmp_path / "alias.deb").symlink_to("keep.db")
    os.link(tmp_path / "linked.deb", tmp_path / "hard.deb")
    assert server.clean_debs(tmp_path) == 7
    assert not (tmp_path / "old.deb").exists()
    assert len(list(tmp_path.iterdir())) == 7
    assert (tmp_path / "keep.db").read_bytes() == b"payload"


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
        with sqlite3.connect(tmp_path / "backups/before-qq-1.8.5.sqlite3") as db:
            assert db.execute("select id from t").fetchall() == [(1,)]
    finally:
        os.umask(mask)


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

    def inspect(kind, name, optional=False):
        if kind == "image":
            return {"Id": "snapshot"}
        if optional and name not in active:
            return None
        return active[name]

    def run(*args, **kwargs):
        phase["calls"].append(args)
        assert not any(s.startswith("oj-") for s in args)
        assert "down" not in args and "prune" not in args and "--remove-orphans" not in args
        if args[0] == "exec":
            if args[-1] == server.BACKUP:
                assert phase["probe"] == "QR"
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
                    "mem_limit": str(640 * server.MIB)
                }
            return json.dumps(doc)
        if cmd[0] == "run":
            assert "--no-deps" in cmd and "--rm" in cmd
            if cmd[-1] == server.PROBE:
                if phase["action"] == "pressure":
                    monkeypatch.setattr(server, "available", lambda: 400)
                if phase["action"] == "restart":
                    snapshot["/oj-api"] = ("api", "1")
                return "CAIBAO_PROBE=" + phase["probe"]
            assert "initialize" in cmd[-1]
        elif cmd[0] == "up":
            assert "--no-deps" in cmd and "--no-build" in cmd
            if cmd[-1] == "qq1":
                active[qq] = item("qq1", "caibao-qq:new", [])
            else:
                assert cmd[-1] == "console"
                active[console] = (
                    item("console", "caibao-console:new", ["CAIBAO_QQ_COUNT=1"])
                    if patched
                    else copy.deepcopy(before)
                )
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
