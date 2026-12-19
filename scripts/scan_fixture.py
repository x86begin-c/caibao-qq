"""Local test-only WebUI contract. Never contacts an actual login provider."""

import asyncio
import hashlib
import json
import os
import socket
import subprocess
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request

from app import hosted
from app.db import DATA, DB, NapCatBinding
from scripts.windows_groups import GroupPipe

QR = "https://txz.qq.com/p?k=INVALID-QR-ISOLATED-UI-TEST"
SECRET = "browser-test-WebUI"
CREDENTIAL = "test-only-credential"


class LocalNapCat:
    def __init__(self, port):
        self.target = f"ws://127.0.0.1:{port}"
        self.network = {"websocketClients": []}
        self.checks = None
        self.writes = []
        self.operations = set()
        self.pipe = None
        self.write_log = DATA / "browser-submissions.jsonl"
        self.server_mode = os.getenv("UI_TEST_HOSTED") == "1"
        self.automatic = ""
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.bind(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self.socket.getsockname()[1]}"
        os.environ["NAPCAT_WEBUI_URLS"] = self.url
        os.environ["NAPCAT_REVERSE_URL"] = self.target
        if self.server_mode:
            # These overrides live only in the isolated browser fixture process.
            os.environ["CAIBAO_QQ_COUNT"] = "1"
            hosted.ROOT = DATA / "private"
            (hosted.ROOT / "qq1").mkdir(parents=True)
            hosted.endpoints = lambda: (self.url,)
            hosted.PRIVATE_REVERSE = self.target
            if os.getenv("UI_TEST_WINDOWS") == "1":
                self.setup_state = "available"
                self.setup_progress = None
                self.setup_download = None
                self.requests = 0
                process = subprocess.Popen(
                    ["node", "tests/napcat-group-peer.cjs", "--native", str(self.write_log)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                )
                self.pipe = GroupPipe(process)
                self.ready = hosted.Windows(
                    hosted.ROOT, 1, port, lambda _: "", groups={1: self.pipe}
                )
                hosted.desktop = hosted.Windows(
                    hosted.ROOT, 1, port, lambda _: "待确认", True, setup=self
                )
        self.web = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

        @self.web.api_route("/api/{path:path}", methods=["GET", "POST"])
        async def webui(path: str, request: Request):
            data = await self.perform(path, request)
            return {"code": 0, "message": "success", "data": data}

        if self.server_mode:

            @self.web.post("/simulate-windows-confirmation/{answer}")
            async def approve(answer: str):
                if answer == "yes":
                    assert self.setup_state == "confirming"
                    self.setup_state = "installing"
                    self.setup_progress = 67
                    self.setup_download = {
                        "received": 83558400,
                        "size": 124162399,
                        "resumed": 37355520,
                        "speed": 655360,
                    }
                elif answer == "installed":
                    assert self.setup_state == "installing"
                    hosted.desktop = self.ready
                    self.setup_state = "ready"
                else:
                    self.setup_state = "declined"
                return {"requests": self.requests}

            @self.web.post("/simulate-phone-confirmation")
            async def phone():
                self.checks = 0
                return {"ok": True}

            @self.web.get("/test-applications")
            async def applications():
                if self.pipe and self.write_log.exists():
                    return [json.loads(s) for s in self.write_log.read_text("utf-8").splitlines()]
                return self.writes

            @self.web.get("/test-result")
            async def result():
                return {
                    "auto": self.automatic,
                    "connections": len(self.network["websocketClients"]),
                }

    def request_setup(self):
        self.requests += 1
        self.setup_state = "confirming"

    async def perform(self, path, request):
        if path == "auth/login":
            body = await request.json()
            secret = hosted.access(1) if self.server_mode else SECRET
            assert body["hash"] == hashlib.sha256((secret + ".napcat").encode()).hexdigest()
            if self.server_mode:
                return {"Credential": CREDENTIAL}
            if not body.get("totpCode"):
                return {"require2FA": True}
            assert body.get("totpCode") == "084261"
            return {"Credential": CREDENTIAL}
        assert request.headers["authorization"] == "Bearer " + CREDENTIAL
        if self.server_mode and path.startswith("Plugin/ext/napcat-plugin-caibao-groups/"):
            assert not self.pipe, "The managed Windows flow must use the private client pipe"
            route = path.rsplit("/", 1)[-1]
            payload = await request.json()
            assert route in ("inspect", "apply")
            if route == "apply":
                assert payload["confirmed"] is True and payload["operation"] not in self.operations
                self.operations.add(payload["operation"])
                await asyncio.sleep(0.85)
            process = await asyncio.create_subprocess_exec(
                "node",
                "tests/napcat-group-peer.cjs",
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
            )
            stdout, _ = await process.communicate(
                json.dumps({"route": route, "body": payload}).encode()
            )
            assert process.returncode == 0
            output = json.loads(stdout)
            self.writes.extend(output["writes"])
            return output["data"]
        if path == "QQLogin/SetQuickLoginQQ":
            self.automatic = (await request.json())["uin"]
            return None
        if path == "QQLogin/RefreshQRcode":
            self.checks = 0
            return {"qrcodeurl": QR + "&new=1"}
        if path == "QQLogin/CheckLoginStatus":
            if self.checks is None:
                return {"isLogin": False, "qrcodeurl": QR}
            self.checks += 1
            if self.checks < 2:
                return {"isLogin": False, "loginPhase": "qrcode_scanned"}
            return {"isLogin": True, "loginPhase": "ready"}
        if path == "OB11Config/SetConfig":
            data = await request.json()
            self.network = json.loads(data["config"])["network"]
            assert len(self.network["websocketClients"]) == 1
            return None
        return {
            "auth/logout": None,
            "base/GetNapCatVersion": {"version": "4.9.0-test"},
            "base/QQVersion": "9.9.19-test",
            "QQLogin/GetQQLoginInfo": {"uin": "12345678", "nick": "回归测试", "online": True},
            "QQLogin/GetQuickLoginQQ": self.automatic,
            "OB11Config/GetConfig": {"network": self.network},
        }[path]

    async def token(self):
        async with asyncio.timeout(15):
            while True:
                with DB() as db:
                    link = db.get(NapCatBinding, 1)
                    if link and link.configured:
                        break
                await asyncio.sleep(0.05)
        row = self.network["websocketClients"][0]
        assert row["url"] == self.target + "/onebot/1"
        assert row["enable"] and row["messagePostFormat"] == "array"
        return row["token"]


@asynccontextmanager
async def login_service(port):
    service = LocalNapCat(port)
    server = uvicorn.Server(uvicorn.Config(service.web, log_level="error", access_log=False))
    task = asyncio.create_task(server.serve(sockets=[service.socket]))
    try:
        while not server.started:
            if task.done():
                raise RuntimeError("test login server failed")
            await asyncio.sleep(0.05)
        yield service
    finally:
        server.should_exit = True
        await task
        if service.pipe:
            service.pipe.close()
            service.pipe.process.wait(timeout=5)
