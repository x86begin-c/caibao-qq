import os
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing

from conftest import TEST_PASSWORD, graph, ok
from cryptography.fernet import Fernet

from app.core import digest
from app.db import DATA, DB, Session, now
from app.maintenance import reset_admin


def test_owner_reset_removes_sessions(admin, monkeypatch):
    c = admin
    password = "fresh-local-password-42"
    monkeypatch.setattr("getpass.getpass", lambda msg: password)
    reset_admin("admin")
    assert not ok(c.get("/api/session"))["user"]
    assert (
        c.post("/api/login", json={"name": "admin", "password": TEST_PASSWORD}).status_code == 401
    )
    assert ok(c.post("/api/login", json={"name": "admin", "password": password}))["role"] == "admin"
    with DB() as db:
        assert db.query(Session).count() == 1
    logs = ok(c.get("/api/logs?area=audit"))
    assert "重置管理员" in str(logs) and password not in str(logs)
    assert digest(password) not in str(logs)


def test_restore_isolated_database(admin, acct, tmp_path):
    c = admin
    job = graph(acct, [{"type": "notify", "value": "提醒"}], "schedule")
    job["schedule"] = {"mode": "once", "at": now() + 1200}
    ok(c.post("/api/jobs", json=job))
    backup = DATA / "backups" / ok(c.post("/api/backups"))["name"]
    root = tmp_path / "new data"
    root.mkdir()
    shutil.copyfile(DATA / "master.key", root / "master.key")
    env = {**os.environ, "DATA_DIR": str(root)}

    def run(*flags, **params):
        return subprocess.run(
            [sys.executable, "-m", "app.maintenance", *flags],
            env={**env, **params},
            text=True,
            capture_output=True,
            timeout=20,
        )

    assert run("verify", backup, YUNQIAO_KEY=Fernet.generate_key().decode()).returncode != 0
    assert run("verify", backup).returncode == 0
    assert run("restore", backup).returncode != 0
    assert not (root / "yunqiao.db").exists()
    for _ in range(2):
        result = run("restore", backup, "--stopped")
        assert result.returncode == 0, result.stderr
        with closing(sqlite3.connect(root / "yunqiao.db")) as db:
            assert db.execute("select enabled from accounts").fetchone() == (0,)
            assert db.execute("select state from jobs").fetchone() == ("paused",)
            assert db.execute("select count(*) from sessions").fetchone() == (0,)
            assert db.execute("pragma integrity_check").fetchone() == ("ok",)
    assert len(list((root / "backups").glob("before-restore-*.db"))) == 1
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("select enabled from accounts").fetchone() == (1,)
        assert db.execute("select state from jobs").fetchone() == ("active",)
    assert ok(c.get("/api/session"))["user"]["role"] == "admin"
