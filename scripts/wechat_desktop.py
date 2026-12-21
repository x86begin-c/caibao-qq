"""The interactive end of the WeChat bridge. Run with start-wechat.cmd."""

from __future__ import annotations

import ctypes
import getpass
import io
import json
import re
import sys
from contextlib import redirect_stdout
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from . import wechat_driver as driver
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import wechat_driver as driver

ACTION = {
    "probe": "检测组件",
    "identify": "核对当前账号。仅发送当前工作区专用的账号指纹",
    "friends": "读取并同步好友显示名称",
    "groups": "读取并同步群聊名称",
    "members": "读取此群的成员名称",
    "common": "读取与此好友的共同群聊名称",
    "inbox": "查看最近会话与消息摘要",
    "history": "读取此会话最近 20 条消息，可能改变微信未读状态",
    "requests": "查看新的朋友，不自动通过或清除",
    "open": "在微信打开此会话",
    "send": "发送微信文字消息",
    "apply": "搜索指定号码，核实资料后发起好友申请",
    "picker": "打开微信发起群聊窗口，由本人选择成员并确认邀请",
    "pin": "在微信置顶聊天",
    "unpin": "在微信取消置顶",
    "mute": "在微信开启免打扰",
    "unmute": "在微信关闭免打扰",
    "star": "在微信设为星标好友",
    "unstar": "在微信取消星标",
}
SIMPLE = {"probe", "identify", "friends", "groups", "inbox", "requests", "picker"}
WRITES = {"send", "apply", "pin", "unpin", "mute", "unmute", "star", "unstar"}
BLOCKED = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]")
DESKTOP_STATE = {
    "ready": "界面可用，可到财宝核对账号",
    "hidden": "请从系统托盘打开微信主窗口，保持桌面解锁",
    "multiple": "存在多个微信窗口，请保留当前账号主界面",
    "login": "请在 Windows 微信客户端登录",
    "inaccessible": "当前微信界面未开放可识别的控件，可使用手工模式",
    "closed": "请先启动微信",
    "sdk": "组件加载失败，请检查完整包与运行环境",
    "version": "当前微信版本或窗口不匹配",
    "window": "未找到微信主窗口，请打开微信并登录",
    "missing": "请先安装官方 Windows 微信 4.x",
}
LOCK_HANDLE = None


def parse_pair(text):
    parts = text.split()
    if len(parts) != 2 or not re.fullmatch("[A-Za-z0-9_-]{43}", parts[1]):
        raise ValueError()
    origin, code = parts
    if not re.fullmatch(r"https?://[A-Za-z0-9.-]+(?::[1-9][0-9]{0,4})?", origin):
        raise ValueError()
    u = urlsplit(origin)
    local = u.hostname == "127.0.0.1"
    if not u.hostname or u.port == 0 or (u.scheme != "https" and not local):
        raise ValueError()
    return ("wss" if u.scheme == "https" else "ws") + "://" + u.netloc + "/api/wechat/link", code


def confirm(text):
    # Default to No. An operation needs affirmative approval on this desktop.
    return (
        ctypes.windll.user32.MessageBoxW(
            None, text, "财宝 · 微信助手", 0x4 | 0x100 | 0x30 | 0x40000
        )
        == 6
    )


def reserve_desktop():
    global LOCK_HANDLE
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    LOCK_HANDLE = kernel.CreateMutexW(None, False, "Local\\CaibaoWeChatInteractive")
    if not LOCK_HANDLE or ctypes.get_last_error() == 183:
        raise RuntimeError("已有微信助手")


def valid(op, params):
    if not isinstance(op, str) or op not in ACTION or not isinstance(params, dict):
        return False
    if op in SIMPLE:
        return not params
    fields = {"name", "kind"}
    if op in {"send", "apply"}:
        fields.add("body")
    if set(params) != fields or not all(isinstance(v, str) for v in params.values()):
        return False
    name, kind = params["name"], params["kind"]
    if (
        kind not in {"user", "group"}
        or (op == "members" and kind != "group")
        or (op in {"star", "unstar", "apply", "common"} and kind != "user")
    ):
        return False
    if (
        not name
        or name.strip() != name
        or "\n" in name
        or "\t" in name
        or len(name) > 128
        or BLOCKED.search(name)
    ):
        return False
    body = params.get("body", "")
    if BLOCKED.search(body):
        return False
    if op == "apply":
        return (
            bool(re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{5,19}|1[3-9][0-9]{9}", name))
            and len(body) <= 100
        )
    if op == "send":
        return bool(body.strip()) and len(body) <= 1900
    return True


def description(host, op, p):
    text = f"来自 {host}\n\n{ACTION[op]}"
    if name := p.get("name"):
        text += "\n" + ("群聊" if p["kind"] == "group" else "对象") + " · " + name
    if body := p.get("body"):
        text += "\n\n" + body + "\n\n—— 正文结束 ——"
    if op in WRITES:
        text += "\n\n请核对对象、内容及授权。本次将直接操作微信。"
    else:
        text += "\n\n结果会返回财宝。操作期间请勿使用鼠标和键盘。"
    return text + "\n仅允许本次操作？"


def send(ws, payload):
    wire = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if len(wire.encode()) > 2_000_000:
        raise driver.DesktopIssue("invalid")
    ws.send(wire)


class LocalClient:
    def __init__(self, host, salt, identity, *, diagnostic=False):
        if not re.fullmatch("[a-f0-9]{48}", salt) or (
            identity and not re.fullmatch("[a-f0-9]{64}", identity)
        ):
            raise ValueError()
        self.host = host
        self.salt = salt
        self.expected = identity
        self.verified = False
        self.diagnostic = diagnostic

    def same(self, wx):
        driver.desktop_window()
        actual = driver.account_code(wx, self.salt)
        if self.expected and actual != self.expected:
            self.verified = False
            raise driver.DesktopIssue("different")
        return actual

    def perform(self, ws, ref, op, p):
        if op == "probe":
            info = driver.diagnose()
            if info["state"] != "ready":
                self.verified = False
            return info
        if self.diagnostic:
            raise driver.DesktopIssue("denied")
        if op != "identify" and not self.verified:
            raise driver.DesktopIssue("identity")
        if not confirm(description(self.host, op, p)):
            raise driver.DesktopIssue("denied")
        wx = driver.driver()
        if op == "identify":
            self.verified = False
            self.expected = self.same(wx)
            self.verified = True
            return self.expected
        self.same(wx)
        window = None
        if op == "apply":
            window = driver.prepare_application(wx, p["name"])
            if not confirm(
                "请核对微信搜索结果，确认是本人后再发送。\n\n" + description(self.host, op, p)
            ):
                window[1].close()
                raise driver.DesktopIssue("denied")
        elif "name" in p:
            window = driver.prepare_dialog(wx, p["kind"], p["name"])
            if op in WRITES and not confirm(
                "请对照电脑上已打开的微信会话，遇到同名请选否。\n\n" + description(self.host, op, p)
            ):
                raise driver.DesktopIssue("denied")
        # Never proceed on a stale or revoked confirmation after a local prompt.
        send(ws, {"ref": ref, "prepared": True})
        if json.loads(ws.recv(timeout=12)) != {"ref": ref, "go": True}:
            raise driver.DesktopIssue("changed")
        result = driver.execute(wx, op, p, window)
        if op not in WRITES and op != "picker":
            self.same(wx)
        return result

    def handle(self, ws, packet):
        if not isinstance(packet, dict) or set(packet) != {"ref", "op", "params"}:
            raise ValueError()
        ref, op, p = packet["ref"], packet["op"], packet["params"]
        if (
            not isinstance(ref, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{22}", ref)
            or not valid(op, p)
        ):
            raise ValueError()
        try:
            # Never forward SDK console output or exceptions to the server.
            with redirect_stdout(io.StringIO()):
                data = self.perform(ws, ref, op, p)
            send(ws, {"ref": ref, "data": data})
        except driver.DesktopIssue as exc:
            send(ws, {"ref": ref, "error": str(exc)})
        except Exception:
            send(ws, {"ref": ref, "error": "interrupted"})


def connect(pair, diagnostic=False):
    from websockets.sync.client import connect as dial

    url, code = parse_pair(pair)
    host = urlsplit(url).netloc
    if not confirm(
        "即将连接财宝后台\n\n"
        + host
        + "\n\n请核对网址。仅在此窗口打开期间连接，关闭后停止。\n每项微信操作需要在本机确认。是否连接？"
    ):
        return
    with dial(
        url, proxy=None, open_timeout=12, close_timeout=4, max_size=16384, compression=None
    ) as ws:
        send(ws, {"v": 1, "code": code})
        greeting = json.loads(ws.recv(timeout=15))
        if greeting.get("accepted") is not True:
            raise ValueError()
        client = LocalClient(host, greeting["salt"], greeting["identity"], diagnostic=diagnostic)
        send(ws, driver.diagnose())
        print("已连接。请返回财宝 → 微信工作台。关闭此窗口即可断开。")
        for packet in ws:
            client.handle(ws, json.loads(packet))


def main():
    if sys.platform != "win32":
        print("请在 Windows 电脑运行微信助手。")
        return 1
    import warnings

    warnings.simplefilter("ignore", SyntaxWarning)
    print("财宝 · 微信助手\n仅在本机操作微信。不会索取微信密码、验证码或登录二维码。")
    if Path(sys.executable).with_name("python314._pth").exists():
        import wechat_setup

        print("正在检查组件，首次启动将从 PyPI 下载并核验约 32 MB 的依赖。")
        try:
            wechat_setup.setup()
        except Exception:
            print("准备组件失败，请检查网络及完整包，联网后重新启动助手。")
            return 1
    info = driver.diagnose()
    print("微信", info["client"] or "未识别", "· pywechat", info["sdk"] or "未安装")
    print(DESKTOP_STATE.get(info["state"], "请检查 Windows 微信"))
    if "--check" in sys.argv:
        return int(not info["sdk"])
    try:
        reserve_desktop()
    except RuntimeError:
        print("已有微信助手正在运行，请勿重复启动。")
        return 1
    print("\n在财宝「微信工作台」生成配对信息，粘贴到此窗口。")
    pair = getpass.getpass("配对信息（不显示，按回车确认）：")
    try:
        connect(pair, diagnostic="--diagnostic" in sys.argv)
    except (KeyboardInterrupt, EOFError):
        return 0
    except Exception:
        print("连接已结束或配对失效，请在财宝重新生成配对信息。")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
