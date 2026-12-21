"""Local test-only protocol peer and app. Never imports production account data."""

import asyncio
import json
import os
import socket
import sys
import tempfile
from pathlib import Path

import uvicorn
from websockets.asyncio.client import connect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


async def serve():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    if os.getenv("UI_TEST_QR") == "1":
        from scan_fixture import login_service

        async with login_service(port) as webui:
            await run(sock, port, webui)
    else:
        await run(sock, port)


async def run(sock, port, webui=None):
    from app.db import DATA, DB, Account
    from app.main import app

    ica_mode = os.getenv("UI_TEST_ICALINGUA") == "1"
    if ica_mode:
        import shutil

        from app import icalingua

        if os.getenv("UI_TEST_LOCAL_LOGIN") == "1":
            icalingua.desktop_port = lambda: port

        async def local_worker(qq, path, *, direct=False, local_password=False):
            mode = "browser"
            if qq == "--diagnose":
                mode = "diagnose-ok" if os.getenv("UI_TEST_LOCAL_LOGIN") == "1" else "diagnose"
            elif local_password:
                mode = {
                    "22998877": "local-device",
                    "33998877": "local-cancel",
                    "44998877": "local-error",
                    "55998877": "local-verify",
                }.get(qq, "local-wait")
            elif webui:
                mode = "transport"
            elif qq == "22998877":
                mode = "denied"
            path.mkdir(parents=True, exist_ok=True)
            return await asyncio.create_subprocess_exec(
                shutil.which("node"),
                str(ROOT / "tests/local_worker.cjs"),
                qq,
                mode,
                cwd=path,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
            )

        icalingua.launch = local_worker

    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
    task = asyncio.create_task(server.serve(sockets=[sock]))
    try:
        while not server.started:
            if task.done():
                raise RuntimeError("test server failed")
            await asyncio.sleep(0.05)
        init = {"port": port, "code": (DATA / "setup-code").read_text()}
        if webui:
            init["login"] = webui.url
        print("UI_FIXTURE " + json.dumps(init), flush=True)
        if ica_mode and not webui:
            return await task
        while not task.done():
            with DB() as db:
                if db.get(Account, 1):
                    break
            await asyncio.sleep(0.1)
        if task.done():
            return
        if os.getenv("UI_TEST_NAPCAT_FRIENDS") == "1":
            from app import napcat_friends
            from app.db import NapCatBinding

            class FixtureChannel:
                prepared = None

                async def rpc(self, packet):
                    if packet["action"] == "receipt":
                        assert packet["since"] > 0 and "confirmed" not in packet
                        if packet["target"].endswith("2"):
                            return {"state": "missing"}
                        return {"state": "outgoing"}
                    if packet["action"] == "inspect":
                        if packet["target"].startswith("4123") and packet["target"].endswith("4"):
                            return {"state": "question"}
                        self.prepared = packet
                        return {"state": "ready", "rule": 1}
                    assert packet["action"] == "apply" and packet["confirmed"]
                    for k in ("qq", "target", "id"):
                        assert self.prepared[k] == packet[k]
                    self.prepared = None
                    if packet["target"].startswith("4123") and packet["target"].endswith("6"):
                        return {"state": "rejected", "code": 170}
                    if packet["target"].endswith("2"):
                        return {"state": "unmatched"}
                    return {"state": "submitted"}

            with DB.begin() as db:
                db.add(
                    NapCatBinding(account=1, endpoint="fixture", configured=True, qq_version="1")
                )
            napcat_friends.channels["fixture"] = FixtureChannel()
        token = await webui.token() if webui else "UI-integration-token"
        headers = {
            "X-Self-ID": "12345678",
            "X-Client-Role": "Universal",
            "Authorization": "Bearer " + token,
        }
        async with connect(
            f"ws://127.0.0.1:{port}/onebot/1",
            additional_headers=headers,
            proxy=None,
            max_size=12_582_912,
        ) as ws:
            mid = 50
            friends = [{"user_id": 23456789, "nickname": "测试联系人"}]
            actions = os.getenv("UI_TEST_FRIEND_ACTIONS") == "1"
            if actions or os.getenv("UI_TEST_WINDOWS") == "1":
                friends.extend(
                    [
                        {"user_id": 12345678, "nickname": "本人"},
                        {"user_id": 22334455, "nickname": "测试好友乙"},
                        {"user_id": 33445566, "nickname": "未选择的好友"},
                    ]
                )
            candidate = {
                "group_id": 66778899,
                "user_id": 34567890,
                "nickname": "群成员甲",
                "role": "member",
            }
            test_requests = os.getenv("UI_TEST_REQUESTS") == "1"
            task_members = {}
            if os.getenv("UI_TEST_NAPCAT_FRIENDS") == "1":
                for offset, client in enumerate(("桌面", "手机")):
                    for i in range(115):
                        number = 4150000000 + offset * 1000 + i
                        task_members[number] = {
                            **candidate,
                            "user_id": number,
                            "nickname": f"{client}群友 {i}",
                            "role": {0: "owner", 1: "admin"}.get(i, "member"),
                            "level": "70",
                            "qq_level": {2: 9, 3: 0}.get(i, 10),
                        }
            announced = False
            async for raw in ws:
                action = json.loads(raw)
                op = action["action"]
                value = {
                    "get_login_info": {"user_id": 12345678, "nickname": "回归测试"},
                    "get_status": {"online": True, "good": True},
                    "get_version_info": {
                        "app_name": "NapCat.Onebot",
                        "app_version": "1.0",
                        "protocol_version": "v11",
                    },
                    "get_friend_list": friends,
                    "get_group_list": [
                        {"group_id": 66778899, "group_name": "测试群", "member_count": 3}
                    ],
                    "get_group_member_list": [
                        {
                            "group_id": 66778899,
                            "user_id": 23456789,
                            "nickname": "测试联系人",
                            "role": "member",
                        },
                        candidate,
                    ],
                    "get_group_member_info": candidate,
                    "send_private_msg": {"message_id": mid},
                }.get(op)
                if test_requests and op == "get_stranger_info":
                    value = {"user_id": action["params"]["user_id"], "nickname": "按号查找测试"}
                    if value["user_id"] in task_members and value["user_id"] % 1000 == 4:
                        value["qqLevel"] = 10
                if op == "get_group_list" and os.getenv("UI_TEST_GROUP_IMPORT") == "1":
                    value = [
                        {
                            "group_id": 7800000 + i,
                            "group_name": f"模拟群 {i}",
                            "member_count": 20 + i,
                        }
                        for i in range(35)
                    ]
                if test_requests and op == "get_group_list" and not announced:
                    announced = True
                    if os.getenv("UI_TEST_REPORTS") == "1":
                        from ui_records import history

                        value = await asyncio.to_thread(history)
                    if os.getenv("UI_TEST_MESSAGES") == "1":
                        await ws.send(
                            json.dumps(
                                dict(
                                    self_id=12345678,
                                    post_type="message",
                                    message_type="private",
                                    user_id=23456789,
                                    message_id=93,
                                    sender={
                                        "nickname": "林小夏"
                                        if os.getenv("UI_TEST_REPORTS") == "1"
                                        else "测试联系人"
                                    },
                                    message=[
                                        {"type": "text", "data": {"text": "活动的报名时间是哪天？"}}
                                    ],
                                )
                            )
                        )
                    for i, (kind, subtype, text) in enumerate(
                        [
                            ("friend", "", "希望了解一下本周的活动安排"),
                            ("group", "add", "朋友推荐，来加入读书会"),
                            ("friend", "", "通过网站联系"),
                            ("group", "invite", "社群邀请"),
                        ]
                    ):
                        await ws.send(
                            json.dumps(
                                dict(
                                    self_id=12345678,
                                    post_type="request",
                                    request_type=kind,
                                    sub_type=subtype,
                                    comment=text,
                                    **({"group_id": 66778899} if kind == "group" else {}),
                                    user_id=43454560 + i,
                                    flag="fixture-request-" + str(i),
                                )
                            )
                        )
                if task_members and op == "get_group_member_list":
                    value = [
                        {**m, "qq_level": 0} if 4 <= n % 1000 <= 8 else m
                        for n, m in task_members.items()
                    ]
                elif test_requests and op == "get_group_member_list":
                    value.extend(
                        {**candidate, "user_id": 34567891 + i, "nickname": f"群成员 {i + 2}"}
                        for i in range(28)
                    )
                if test_requests and op in ("set_friend_add_request", "set_group_add_request"):
                    assert action["params"]["flag"] in {
                        "fixture-request-0",
                        "fixture-request-1",
                        "fixture-request-2",
                    }
                    value = {"ok": True}
                if (
                    test_requests
                    and op == "get_group_member_info"
                    and action["params"]["user_id"] == 12345678
                ):
                    value = {**candidate, "user_id": 12345678, "role": "owner"}
                elif op == "get_group_member_info" and task_members:
                    value = task_members[action["params"]["user_id"]]
                    if value["user_id"] % 1000 == 4:
                        value = {**value, "qq_level": 0}
                elif op == "get_group_member_info":
                    assert action["params"]["user_id"] == 34567890
                    # The next explicit sync sees the independently accepted request.
                    friends.append({"user_id": 34567890, "nickname": "群成员甲"})
                if op == "send_private_msg":
                    assert action["params"]["user_id"] in (
                        [23456789, 22334455] if actions else [23456789]
                    )
                    segments = action["params"]["message"]
                    if segments[0].get("data", {}).get("text") == "移动端回执测试":
                        assert segments[1]["type"] == "image"
                        assert segments[1]["data"]["file"].startswith("base64:///9j/")
                    mid += 1
                await ws.send(
                    json.dumps(
                        {
                            "echo": action["echo"],
                            "status": "ok" if value else "failed",
                            "retcode": 0 if value else 1404,
                            "data": value,
                        }
                    )
                )
    finally:
        server.should_exit = True
        await task


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="caibao-ui-") as folder:
        os.environ["DATA_DIR"] = folder
        for k in (
            "CAIBAO_QQ_COUNT",
            "CAIBAO_KEY",
            "YUNQIAO_KEY",
            "DATABASE_URL",
            "SECURE_COOKIE",
            "NAPCAT_WEBUI_URLS",
            "NAPCAT_WEBUI_TOKEN",
            "NAPCAT_REVERSE_URL",
        ):
            os.environ.pop(k, None)
        asyncio.run(serve())
