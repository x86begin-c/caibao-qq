"""Each test owns its database, key, session and isolated application lifespan."""

import os
import tempfile
from time import monotonic, sleep

os.environ.pop("CAIBAO_KEY", None)
os.environ.pop("YUNQIAO_KEY", None)
os.environ.pop("DATABASE_URL", None)
os.environ.pop("SECURE_COOKIE", None)
os.environ.pop("CAIBAO_QQ_COUNT", None)
os.environ["TRUSTED_OUTBOUND_HOSTS"] = "127.0.0.1"
temp = tempfile.TemporaryDirectory(prefix="caibao-test-")
os.environ["DATA_DIR"] = temp.name

import pytest
from fastapi.testclient import TestClient

from app import auth, onebot
from app.db import DATA, Base, engine
from app.main import app

TEST_PASSWORD = "a-secure-test-password"
ACCESS = "test-token-1234567890"
QQ = "12345678"
H = {"X-Caibao": "1"}


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    auth.failures.clear()
    with TestClient(app, headers=H) as c:
        yield c
    assert not onebot.links
    engine.dispose()


@pytest.fixture()
def admin(client):
    c = client
    r = c.post(
        "/api/login",
        json={
            "name": "admin",
            "password": TEST_PASSWORD,
            "code": (DATA / "setup-code").read_text(),
        },
    )
    assert r.status_code == 200, r.text
    assert not (DATA / "setup-code").exists()
    return c


def create(c, **kwargs):
    r = c.post("/api/accounts", json={"qq": QQ, "token": ACCESS, **kwargs})
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.fixture()
def acct(admin):
    return create(admin)


def eventually(fn, timeout=5):
    start = monotonic()
    while monotonic() - start < timeout:
        res = fn()
        if res:
            return res
        sleep(0.04)
    raise AssertionError(f"condition not satisfied: {fn!r}")


def ok(r):
    assert 200 <= r.status_code < 300, r.text
    return r.json()


def register(c, aid, qq="34567890", consent="allowed", **kwargs):
    return ok(
        c.post(
            f"/api/accounts/{aid}/contacts",
            json={
                "qq": qq,
                "consent": consent,
                "proof": "客户确认许可",
                "alias": "客户",
                "policy": {"scopes": ["manual", "welcome"]},
                "stage": "interested",
                **kwargs,
            },
        )
    )


def graph(aid, types, trigger="private", **other):
    nodes = [
        {"id": str(i), "type": t} if isinstance(t, str) else {"id": str(i), **t}
        for i, t in enumerate(["start", *types])
    ]
    edges = [{"source": str(i), "target": str(i + 1)} for i in range(len(nodes) - 1)]
    return {
        "kind": "flow",
        "account": aid,
        "name": "测试流程",
        "trigger": trigger,
        "payload": {"nodes": nodes, "edges": edges, **other},
    }
