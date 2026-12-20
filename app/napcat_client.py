"""Small client for the NapCat WebUI. This is separate from OneBot and QQ Open Platform."""

import asyncio
import json
import os
import re
from dataclasses import dataclass
from functools import cache
from urllib.parse import parse_qs, urlsplit

import httpx

from . import hosted
from .core import Problem, digest, require

LOCAL = {"127.0.0.1", "localhost", "::1", "host.docker.internal"}
LIMIT = 2 * 1024 * 1024
UNAVAILABLE = "财宝无法连接 NapCat。请在运行 QQ 的电脑上启动 NapCat，并检查管理端口。"
UNSUPPORTED = "当前服务没有返回兼容的 NapCat 数据，请确认管理地址和版本。"
LOGIN_REQUIRED = "NapCat 登录授权已失效，请重新连接。"
BAD_QR = "未识别出可信的 QQ 登录码，请在自己的电脑上检查 NapCat。"


def base_url(value, protocols):
    message = "请检查服务端的 NAPCAT_WEBUI_URLS 和 NAPCAT_REVERSE_URL 地址配置"
    try:
        url = urlsplit(value)
        require(
            url.scheme in protocols
            and url.hostname
            and url.username is None
            and url.password is None
            and url.path in ("", "/")
            and not url.query
            and not url.fragment
            and (url.port is None or url.port > 0)
            and not re.search(r"[\s\\?#]", value),
            message,
        )
    except ValueError:
        raise Problem(message) from None
    return f"{url.scheme}://{url.netloc.lower()}"


def sources():
    if slots := hosted.endpoints():
        return list(slots)
    value = os.getenv("NAPCAT_WEBUI_URLS") or "http://127.0.0.1:6099"
    urls = [base_url(item.strip(), ("http", "https")) for item in value.split(",")]
    require(0 < len(urls) <= 32 and len(set(urls)) == len(urls), "请检查 NapCat 实例数量或重复地址")
    return urls


def reverse_base():
    if hosted.endpoints():
        return hosted.reverse()
    return base_url(
        os.getenv("NAPCAT_REVERSE_URL") or "ws://127.0.0.1:" + os.getenv("PORT", "3000"),
        ("ws", "wss"),
    )


def parse_access(value: str, base: str) -> str:
    """Only extract a key. A pasted console line must never determine an outbound destination."""
    value = value.strip()
    if "://" in value:
        error = "请复制所选 NapCat 的完整 WebUi User Panel Url，地址和端口应与实例匹配。"
        match = re.search(r"https?://\S+", value)
        require(match, error)
        try:
            entered = urlsplit(match.group())
            source = urlsplit(base)
            local = entered.hostname in LOCAL and source.hostname in LOCAL
            require(
                entered.hostname
                and (local or entered.hostname == source.hostname)
                and entered.scheme == source.scheme
                and entered.port == source.port
                and entered.path.rstrip("/") == "/webui"
                and entered.username is None
                and not entered.fragment,
                error,
            )
            query = parse_qs(entered.query, max_num_fields=4, keep_blank_values=True)
        except ValueError:
            raise Problem(error) from None
        require(len(query.get("token", [])) == 1, error)
        value = query["token"][0]
    require(
        value and len(value) <= 512 and not re.search(r"[\x00-\x1f\x7f\s]", value),
        "请粘贴 NapCat 启动窗口里的管理链接或 WebUI 密钥",
    )
    return digest(value + ".napcat")


def qq_code(value):
    # Display only a native QQ sign-in payload. Never fetch the URL, follow redirects or embed it.
    require(
        isinstance(value, str)
        and len(value) <= 1024
        and re.fullmatch(r"https://txz\.qq\.com/p\?[a-zA-Z0-9!$&'()*+,\-./:;=?@_~%]+", value),
        BAD_QR,
    )
    params = parse_qs(urlsplit(value).query, keep_blank_values=True)
    require(len(params.get("k", [])) == 1 and params["k"][0].strip(), BAD_QR)
    return value


def object_data(value):
    require(isinstance(value, dict), UNSUPPORTED)
    return value


@cache
def _webui_tls():
    # Loading the CA bundle on each poll can block the Windows event loop for
    # seconds. Only reuse verification settings, never credentials or cookies.
    return httpx.create_ssl_context(verify=True, trust_env=False)


def connection(timeout=5):
    # Don't inherit workstation proxy settings or follow redirects with WebUI credentials.
    return httpx.AsyncClient(
        verify=_webui_tls(), trust_env=False, follow_redirects=False, timeout=timeout
    )


@dataclass
class WebUI:
    base: str
    credential: str = ""

    async def request(self, route, body=None, *, read=False, timeout=None):
        headers = {"Accept": "application/json", "Accept-Encoding": "identity"}
        if self.credential:
            headers["Authorization"] = "Bearer " + self.credential
        try:
            transport = connection(timeout) if timeout else connection()
            async with asyncio.timeout(timeout or 9), transport as client:
                async with client.stream(
                    "GET" if read else "POST",
                    self.base + "/api/" + route,
                    headers=headers,
                    json=None if read else (body or {}),
                ) as result:
                    if result.status_code in (401, 403):
                        raise Problem(LOGIN_REQUIRED)
                    require(result.status_code == 200, UNSUPPORTED)
                    raw = bytearray()
                    async for chunk in result.aiter_bytes():
                        require(len(raw) + len(chunk) <= LIMIT, "NapCat 返回数据过大，已停止接入")
                        raw.extend(chunk)
            reply = object_data(json.loads(raw))
        except (httpx.HTTPError, OSError, TimeoutError):
            raise Problem(UNAVAILABLE) from None
        except (ValueError, RecursionError):
            raise Problem(UNSUPPORTED) from None
        # Avoid echoing remote errors or raw configuration in logs, traces or API responses.
        require(type(reply.get("code")) is int, UNSUPPORTED)
        if reply["code"] != 0:
            message = str(reply.get("message", ""))
            if route == "QQLogin/GetQQLoginQrcode" and message in (
                "QRCode Get Error",
                "QQ Is Logined",
            ):
                return {}
            safe = {
                "Invalid or expired code": "动态验证码错误或已过期，请输入最新的六位验证码。",
                "token is invalid": "NapCat 管理密钥无效，请重新复制本次启动时的完整管理链接。",
                "login rate limit": "NapCat 登录请求过多，请稍后再试。",
                "Authorization Failed": LOGIN_REQUIRED,
                "Token has been revoked": LOGIN_REQUIRED,
                "Not Login": "QQ 尚未就绪，请在手机 QQ 确认后重试。",
            }
            if route.startswith("OB11Config/"):
                fallback = "NapCat 未确认连接配置，请检查配置权限并重试。"
            elif route == "QQLogin/RefreshQRcode":
                fallback = "暂时无法刷新二维码，请在自己的 QQ 客户端检查登录状态。"
            else:
                fallback = UNSUPPORTED
            raise Problem(safe.get(message, fallback))
        return reply.get("data")

    async def authorize(self, access_hash, code):
        packet = {"hash": access_hash}
        if hosted.desktop and hosted.desktop.username and self.base in hosted.endpoints():
            packet["username"] = hosted.desktop.username
        if code:
            packet["totpCode"] = code
        auth = object_data(await self.request("auth/login", packet))
        if auth.get("require2FA") is True:
            return False
        require(
            not auth.get("passwordChangeRequired"),
            "此实例要求先在本机完成管理密码更新，请核对安装后再连接。",
        )
        credential = auth.get("Credential")
        require(
            isinstance(credential, str) and re.fullmatch(r"[!-~]{1,8192}", credential),
            LOGIN_REQUIRED,
        )
        self.credential = credential
        return True

    async def version(self):
        obj = object_data(await self.request("base/GetNapCatVersion", read=True))
        version = obj.get("version")
        require(
            isinstance(version, str)
            and re.fullmatch(r"[vV]?\d+(?:\.\d+){1,4}[-+.\w]*", version)
            and len(version) <= 96,
            UNSUPPORTED,
        )
        return version

    async def state(self):
        state = object_data(await self.request("QQLogin/CheckLoginStatus"))
        require(type(state.get("isLogin")) is bool, UNSUPPORTED)
        return state

    async def resume(self, qq, enable):
        """Keep only QQ's own quick-login preference, never a QQ password."""
        route = "QQLogin/GetQuickLoginQQ"
        old = await self.request(route)
        require(old in (None, "", qq), "此处已有其他账号的恢复设置，请先由部署人员核对。")
        wanted = qq if enable else ""
        if (old or "") != wanted:
            await self.request("QQLogin/SetQuickLoginQQ", {"uin": wanted})
            require(await self.request(route) == wanted, "未能确认重启后的恢复设置。")

    async def identity(self):
        data = object_data(await self.request("QQLogin/GetQQLoginInfo"))
        qq = str(data.get("uin", ""))
        require(
            re.fullmatch(r"[1-9][0-9]{3,15}", qq)
            and data.get("online") is True
            and not {"app_id", "appid", "openid", "open_id", "user_openid"}.intersection(data),
            "没有获得在线的个人 QQ 号，已停止接入。请在电脑 QQ 客户端确认登录。",
        )
        return qq, data

    async def personal(self):
        qq, data = await self.identity()
        version = await self.request("base/QQVersion", read=True)
        require(
            isinstance(version, str)
            and len(version) <= 96
            and re.fullmatch(r"\d+(?:\.\d+){1,4}[-+.\w]*", version),
            "无法确认电脑 QQ 版本，已停止接入。请选择运行个人 QQ 的 NapCat。",
        )
        nick = data.get("nick") or data.get("nickname")
        return {
            "qq": qq,
            "nickname": nick[:100] if isinstance(nick, str) else "",
            "qq_version": version,
        }

    async def scan(self, refresh=False):
        status = await self.state()
        if status["isLogin"]:
            return {"phase": "confirm", **await self.personal()}
        phase = status.get("loginPhase")
        if status.get("isOffline") is True or phase in ("offline", "reconnecting"):
            return {"phase": "offline"}
        if phase in ("qrcode_scanned", "initializing") or status.get("qrLoginAccepted") is True:
            return {"phase": "scanned"}
        qr = status.get("qrcodeurl")
        if refresh:
            result = object_data(await self.request("QQLogin/RefreshQRcode"))
            qr = result.get("qrcodeurl")
        elif status.get("loginError"):
            return {"phase": "expired"}
        elif not qr:
            result = object_data(await self.request("QQLogin/GetQQLoginQrcode"))
            qr = result.get("qrcode")
        return {"phase": "qr", "qr": qq_code(qr)} if qr else {"phase": "preparing"}

    async def config(self):
        obj = object_data(await self.request("OB11Config/GetConfig"))
        entries = object_data(obj.get("network")).get("websocketClients")
        require(
            isinstance(entries, list) and all(isinstance(e, dict) for e in entries),
            "当前 NapCat 不支持此连接配置格式，未修改任何设置。",
        )
        return obj

    async def save(self, config):
        await self.request(
            "OB11Config/SetConfig", {"config": json.dumps(config, ensure_ascii=False)}
        )
