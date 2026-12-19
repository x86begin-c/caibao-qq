import json
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs, urlsplit

import pytest
from conftest import eventually, graph, ok
from test_flow import SECRET, request_hook
from test_onebot import connected, grant, message, pull, rpc


@pytest.fixture()
def external():
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            return

        def do_GET(self):
            parts = urlsplit(self.path)
            data = (
                json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.command == "POST"
                else parse_qs(parts.query)
            )
            calls.append((parts.path, data, self.headers.get("Authorization")))
            if parts.path == "/v1/chat/completions":
                result = {
                    "choices": [
                        {"message": {"content": "收到：" + data["messages"][-1]["content"]}}
                    ]
                }
            elif parts.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", "/secret")
                self.end_headers()
                return
            elif parts.path == "/bad":
                result = {"fake": "wrong contract"}
            else:
                result = {"text": "来自接口的授权商品详情"}
            value = json.dumps(result).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(value)))
            self.end_headers()
            self.wfile.write(value)

        do_POST = do_GET

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    th = Thread(target=server.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{server.server_port}", calls
    server.shutdown()
    server.server_close()
    th.join(3)


def test_openai_adapter_product_and_multiturn(admin, acct, external):
    c = admin
    path = f"/api/accounts/{acct}"
    base, calls = external
    ai = {
        "enabled": True,
        "model": "contract-model",
        "base_url": base + "/v1",
        "api_key": "secure-ai",
        "context": 4,
        "prompt": "一号账号人设",
    }
    ok(c.put(path + "/ai", json=ai))
    ok(c.put(path + "/site", json={"urls": {"product": base + "/p"}, "api_key": "site-secret"}))
    ok(
        c.post(
            "/api/knowledge",
            json={"title": "会员价格", "content": "请确认会员等级", "account": acct},
        )
    )
    assert ok(c.post(path + "/ai/test", json={"q": "会员价格"}))["text"] == "收到：会员价格"
    assert calls[0] == ("/p", {"q": ["会员价格"]}, "Bearer site-secret")
    assert calls[1][0] == "/v1/chat/completions" and calls[1][2] == "Bearer secure-ai"
    req = calls[1][1]
    assert req["model"] == "contract-model" and req["stream"] is False
    assert "一号账号" in req["messages"][0]["content"]
    assert "会员等级" in str(req) and "授权商品详情" in str(req)
    assert c.post(path + "/ai/test", json={"q": "转人工退款"}).status_code == 400
    assert len(calls) == 2
    with connected(c, acct) as ws, ThreadPoolExecutor(1) as pool:
        pull(c, acct, ws, pool)
        grant(c, acct)
        message(ws, 100, "第一次问题")
        assert (
            rpc(ws, "send_private_msg", {"message_id": 1})["message"][0]["data"]["text"]
            == "收到：第一次问题"
        )
        message(ws, 101, "第二次问题")
        assert (
            rpc(ws, "send_private_msg", {"message_id": 2})["message"][0]["data"]["text"]
            == "收到：第二次问题"
        )
        assert any(
            m["role"] == "assistant" and "第一次" in m["content"] for m in calls[-1][1]["messages"]
        )
        eventually(lambda: ok(c.get("/api/stats"))["trend"][-1]["ai"] == 2)
        message(ws, 102, "转人工")
        message(ws, 103, "暂停服务中")
        eventually(lambda: ok(c.get("/api/messages"))["total"] == 6)
        assert len(calls) == 4
        assert ok(c.get("/api/tickets?kind=human"))["total"] == 1


def test_website_contract_and_named_actions(admin, acct, external):
    c = admin
    path = f"/api/accounts/{acct}"
    base, calls = external
    assert c.post(path + "/website/order", json={"q": "订单"}).status_code == 400
    urls = {k: base + "/" + k for k in ["order", "price", "stock", "product", "custom", "consult"]}
    ok(c.put(path + "/site", json={"urls": urls, "secret": SECRET}))
    for op in urls:
        assert (
            ok(c.post(path + "/website/" + op, json={"q": "参数"}))["text"]
            == "来自接口的授权商品详情"
        )
        assert calls[-1][1] == {"q": "参数" if op in ("custom", "consult") else ["参数"]}
    job = graph(
        acct,
        [
            {"type": "api", "api": "price", "value": "{{text}}"},
            {"type": "notify", "value": "价格 {{result}}"},
        ],
        "webhook",
    )
    ok(c.post("/api/jobs", json=job))
    ok(request_hook(c, acct, {"event": "consultation", "id": "evt11", "text": "商品号"}))
    assert (
        eventually(lambda: ok(c.get("/api/tickets?kind=notify"))["items"])[0]["body"]
        == "价格 来自接口的授权商品详情"
    )
    assert calls[-1][1] == {"q": ["商品号"]}
    ok(
        c.put(
            path + "/site",
            json={
                "urls": {
                    "price": base + "/redirect",
                    "stock": base + "/bad",
                    "order": "https://127.0.0.2/data",
                }
            },
        )
    )
    for op in ["price", "stock", "order"]:
        assert c.post(path + "/website/" + op, json={"q": "sample"}).status_code == 400
    assert "/secret" not in [v[0] for v in calls]


def test_bad_outbound_configuration(admin, acct):
    for url in [
        "file:///etc/passwd",
        "https://user:password@127.0.0.1",
        "javascript:alert(1)",
        "https://localhost/test?access_token=a",
        "https://host:99888",
    ]:
        assert admin.put(f"/api/accounts/{acct}/ai", json={"base_url": url}).status_code == 422


def test_group_context_isolation_and_live_price_stock(admin, acct, external):
    from test_onebot import GROUP, TARGET

    c = admin
    path = f"/api/accounts/{acct}"
    root, calls = external
    ok(
        c.put(
            path + "/ai",
            json={
                "model": "contract-model",
                "enabled": True,
                "base_url": root + "/v1",
                "strategy": "all",
                "context": 10,
            },
        )
    )
    urls = {k: root + "/" + k for k in ("price", "stock", "product")}
    ok(c.put(path + "/site", json={"urls": urls}))
    ok(c.post(path + "/ai/test", json={"q": "商品价格和库存信息"}))
    assert [r[0] for r in calls] == ["/price", "/stock", "/v1/chat/completions"]
    with connected(c, acct) as ws, ThreadPoolExecutor(1) as pool:
        pull(c, acct, ws, pool, True)
        grant(c, acct, "group", {"automation": True})
        for i, (person, text) in enumerate(
            [(TARGET, "甲的独立问题"), ("9876543", "乙的咨询"), (TARGET, "甲继续了解")]
        ):
            message(ws, 701 + i, text, GROUP, person)
            response = rpc(ws, "send_group_msg", {"message_id": 800 + i})
            assert response["group_id"] == int(GROUP)
            assert response["message"] == [{"type": "text", "data": {"text": "收到：" + text}}]
            history = calls[-1][1]["messages"]
            if i == 1:
                assert "甲的独立问题" not in str(history)
            if i == 2:
                assert "乙的咨询" not in str(history)
                assert any(
                    h["role"] == "assistant" and "甲的独立问题" in h["content"] for h in history
                )


def test_human_interrupts_approval_and_cross_chat_forwarding(admin, acct):
    from test_onebot import TARGET

    c = admin
    with connected(c, acct) as ws, ThreadPoolExecutor(1) as pool:
        pull(c, acct, ws, pool)
        grant(c, acct)
        graphdata = graph(acct, ["review", {"type": "reply", "value": "处理完成"}])
        graphdata["payload"]["target"] = {"kind": "user", "qq": "11112222"}
        assert c.post("/api/jobs", json=graphdata).status_code == 400
        graphdata["payload"]["target"] = None
        ok(c.post("/api/jobs", json=graphdata))
        message(ws, 155, "帮忙看一下")
        t = eventually(lambda: ok(c.get("/api/tickets?kind=review"))["items"])[0]
        message(ws, 156, "转人工")
        eventually(lambda: ok(c.get("/api/tickets?kind=human"))["total"])
        ok(c.post(f"/api/tickets/{t['id']}", json={"approve": True}))
        eventually(lambda: ok(c.get("/api/runs"))["items"][0]["state"] == "failed")
        assert "转人工" in ok(c.get("/api/jobs"))[0]["detail"]
        assert ok(c.get("/api/messages?qq=" + TARGET))["total"] == 2


def test_local_inspection_and_isolated_trial(admin, acct, external):
    from conftest import create
    from sqlalchemy import select

    from app.db import DB, Message, Ticket

    base, calls = external
    path = f"/api/accounts/{acct}"
    other = create(admin, qq="87877666", token="isolated-second-account")
    for aid, title in [(acct, "活动安排"), (other, "活动安排不应跨账号"), (None, "活动报名")]:
        ok(
            admin.post(
                "/api/knowledge", json={"account": aid, "title": title, "content": "书友报名流程"}
            )
        )
    site = {
        "urls": {"stock": base + "/stock", "price": base + "/price"},
        "api_key": "private-site-key",
    }
    ok(admin.put(path + "/site", json=site))
    inspect = path + "/ai/inspect"
    blocked = ok(admin.post(inspect, json={"q": "我要退款，如何找人工客服？"}))
    assert blocked["sensitive"] == ["人工客服", "退款"]
    assert not blocked["documents"] and not blocked["operations"]
    assert not blocked["configured"]
    normal = ok(admin.post(inspect, json={"q": "活动报名价格和库存"}))
    assert normal["operations"] == ["price", "stock"]
    assert {d["title"] for d in normal["documents"]} == {"活动报名", "活动安排"}
    assert "private-site" not in str(normal) and calls == []
    config = {"enabled": False, "base_url": base + "/v1", "model": "contract", "context": 3}
    ok(admin.put(path + "/ai", json=config))
    trial = path + "/ai/test"
    body = {
        "q": "再确认一下",
        "history": [
            {"role": "user", "content": "超出上限"},
            {"role": "assistant", "content": "退款"},
            {"role": "user", "content": "地点在哪里"},
            {"role": "assistant", "content": "图书馆"},
        ],
    }
    assert ok(admin.post(trial, json=body))["text"] == "收到：再确认一下"
    sent = calls[0][1]["messages"]
    assert sent[-3:] == body["history"][-2:] + [{"role": "user", "content": "再确认一下"}]
    assert "超出上限" not in str(sent) and "退款" not in str(sent)
    ok(admin.put(path + "/ai", json={**config, "context": 0}))
    ok(admin.post(trial, json=body))
    assert "图书馆" not in str(calls[-1])
    for rows in [[{"role": "system", "content": "invalid"}], body["history"] * 9]:
        assert admin.post(trial, json={**body, "history": rows}).status_code == 422
    assert len(calls) == 2
    with DB() as db:
        assert db.scalar(select(Message.id)) is None and db.scalar(select(Ticket.id)) is None
    admin.post("/api/logout")
    assert admin.post(inspect, json={"q": "价格"}).status_code == 401
