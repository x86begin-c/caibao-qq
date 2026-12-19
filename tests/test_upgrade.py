"""Compatibility checks for installations created before the Caibao rename."""

import os
import shutil
import subprocess
import sys

import pytest
from conftest import TEST_PASSWORD, ok
from cryptography.fernet import Fernet

from app import auth, compat
from app.db import DATA, backup_files


def test_select_database_without_touching_wal(tmp_path):
    current = tmp_path / "caibao.db"
    prior = tmp_path / compat.PREVIOUS_DATABASE
    assert compat.local_database(tmp_path) == current
    prior.touch()
    wal = tmp_path / (prior.name + "-wal")
    wal.write_bytes(b"unchanged")
    assert compat.local_database(tmp_path) == prior
    current.touch()
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        compat.local_database(tmp_path)
    assert wal.read_bytes() == b"unchanged"


def test_previous_key_and_conflicting_settings(monkeypatch):
    key = Fernet.generate_key().decode()
    assert not compat.master_key_setting()
    monkeypatch.setenv("YUNQIAO_KEY", key)
    assert compat.master_key_setting() == key
    monkeypatch.setenv("CAIBAO_KEY", key)
    assert compat.master_key_setting() == key
    monkeypatch.setenv("CAIBAO_KEY", Fernet.generate_key().decode())
    with pytest.raises(RuntimeError, match="不一致"):
        compat.master_key_setting()


def test_existing_encrypted_database_is_reused(admin, acct, tmp_path):
    backup = DATA / "backups" / ok(admin.post("/api/backups"))["name"]
    assert backup.name.startswith("caibao-")
    prior = tmp_path / compat.PREVIOUS_DATABASE
    shutil.copyfile(backup, prior)
    env = {**os.environ, "DATA_DIR": str(tmp_path)}
    script = """
from app.core import reveal
from app.db import DB, Account, initialize_schema
from app.auth import initialize, setup_file
initialize_schema()
initialize()
assert not setup_file.exists()
with DB() as db:
    assert reveal(db.query(Account).one().token)
"""
    args = [sys.executable, "-c", script]
    missing = subprocess.run(args, env=env, capture_output=True, text=True)
    assert missing.returncode and "缺少主密钥" in missing.stderr
    assert not (tmp_path / "master.key").exists()
    for key in ("YUNQIAO_KEY", "CAIBAO_KEY"):
        subprocess.run(
            args, env={**env, key: (DATA / "master.key").read_text().strip()}, check=True
        )
    assert not (tmp_path / "caibao.db").exists()
    assert prior.is_file()


def test_previous_backups_sort_by_time_and_preserve_other_files(admin, tmp_path, monkeypatch):
    monkeypatch.setattr("app.db.DATA", tmp_path)
    directory = tmp_path / "backups"
    directory.mkdir()
    for day in range(1, 15):
        prefix = compat.PREVIOUS_NAME if day % 2 else "caibao"
        (directory / f"{prefix}-200101{day:02d}-031000-111111.db").touch()
    personal = directory / "caibao-manual.db"
    personal.touch()
    assert len(backup_files()) == 14
    new = ok(admin.post("/api/backups"))["name"]
    seen = [row["name"] for row in ok(admin.get("/api/backups"))]
    assert len(seen) == 14 and seen[0] == new
    assert seen[-1] == "caibao-20010102-031000-111111.db"
    assert personal.exists() and personal.name not in seen


def test_previous_cookie_header_and_relogin(admin):
    token = admin.cookies[auth.COOKIE]
    admin.cookies.clear()
    admin.cookies.set(auth.PREVIOUS_COOKIE, token, domain="testserver.local", path="/")
    assert ok(admin.get("/api/sessions"))[0]["current"]
    admin.headers.pop("X-Caibao")
    assert admin.post("/api/backups").status_code == 403
    admin.headers["X-YQ"] = "1"
    assert (
        admin.post("/api/backups", headers={"Origin": "https://elsewhere.example"}).status_code
        == 403
    )
    ok(admin.post("/api/backups"))
    ok(admin.post("/api/login", json={"name": "admin", "password": TEST_PASSWORD}))
    assert auth.PREVIOUS_COOKIE not in admin.cookies
    assert admin.cookies[auth.COOKIE] != token
    assert len(ok(admin.get("/api/sessions"))) == 1
    admin.cookies.clear()
    admin.cookies.set(auth.PREVIOUS_COOKIE, token)
    assert admin.get("/api/stats").status_code == 401
