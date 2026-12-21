"""Desktop adapter protocol and UI contract using synthetic controls on any OS."""

import hashlib
import io
import json
import sys
import zipfile
from types import SimpleNamespace

import pytest

from scripts import wechat_desktop as desktop
from scripts import wechat_driver as driver
from scripts import wechat_setup as setup

REF = "r" * 22
SALT = "a" * 48
ID = "b" * 64
PERSON = {"name": "测试老师", "kind": "user"}
TEXT = {**PERSON, "body": "上午好"}


class Wire:
    def __init__(self, allow=True):
        self.log = []
        self.allow = allow

    def send(self, data):
        self.log.append(json.loads(data))

    def recv(self, timeout):
        assert self.log[-1] == {"prepared": True, "ref": REF}
        return json.dumps({"ref": REF, "go": self.allow})


def request(client, wire, op, params=None):
    client.handle(wire, {"ref": REF, "op": op, "params": params or {}})
    return wire.log[-1]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(desktop, "confirm", lambda text: True)
    monkeypatch.setattr(driver, "driver", lambda: object())
    monkeypatch.setattr(driver, "desktop_window", lambda: SimpleNamespace(handle=1))
    monkeypatch.setattr(driver, "account_code", lambda wx, salt: ID)
    monkeypatch.setattr(driver, "prepare_dialog", lambda *args: object())
    return desktop.LocalClient("localhost", SALT, "")


def test_pair_requires_one_ephemeral_code_and_a_single_origin():
    code = "x" * 43
    url = "https://console.example:8443"
    assert desktop.parse_pair(url + " " + code) == (
        "wss://console.example:8443/api/wechat/link",
        code,
    )
    assert desktop.parse_pair("http://127.0.0.1:3000 " + code)[0].startswith("ws://127.0.0.1:")
    for text in [
        "http://remote.example " + code,
        url + "/wrong " + code,
        url + "?query " + code,
        url + " bad",
        url + " " + code + " extra",
    ]:
        with pytest.raises(ValueError):
            desktop.parse_pair(text)


def test_desktop_whitelist_and_diagnostic_never_approve(client, monkeypatch):
    for op, data in [
        ("file", {}),
        ("members", PERSON),
        ("send", PERSON),
        ("probe", PERSON),
        ("send", {**TEXT, "name": "名字\n姓名"}),
        ("apply", TEXT),
        ("send", {**TEXT, "body": "\x00"}),
    ]:
        assert not desktop.valid(op, data)
    assert desktop.valid("apply", {"kind": "user", "name": "User_01", "body": ""})
    assert desktop.valid("picker", {})
    monkeypatch.setattr(desktop, "confirm", lambda text: pytest.fail("unexpected prompt"))
    client.diagnostic = True
    assert request(client, Wire(), "identify")["error"] == "denied"
    assert request(client, Wire(), "friends")["error"] == "denied"


def test_confirm_once_and_recheck_after_local_allow(client, monkeypatch):
    actions = []
    monkeypatch.setattr(
        driver, "execute", lambda wx, op, p, window: actions.append((op, p)) or "review"
    )
    assert request(client, Wire(), "friends")["error"] == "identity"
    assert request(client, Wire(), "identify")["data"] == ID
    wire = Wire(False)
    assert request(client, wire, "send", TEXT)["error"] == "changed" and not actions
    assert request(client, Wire(), "send", TEXT)["data"] == "review" and actions == [("send", TEXT)]
    prompts = iter((True, False))
    monkeypatch.setattr(desktop, "confirm", lambda text: next(prompts))
    assert request(client, Wire(), "send", TEXT)["error"] == "denied" and len(actions) == 1
    monkeypatch.setattr(desktop, "confirm", lambda text: True)
    monkeypatch.setattr(driver, "account_code", lambda wx, salt: "f" * 64)
    assert request(client, Wire(), "send", TEXT)["error"] == "different"
    assert not client.verified and len(actions) == 1


def test_application_search_result_requires_local_review(client, monkeypatch):
    request(client, Wire(), "identify")
    calls = []
    popup = SimpleNamespace(close=lambda: calls.append("close"))
    target = {"kind": "user", "name": "ExampleWX", "body": "申请"}
    monkeypatch.setattr(driver, "prepare_application", lambda wx, n: (calls.append(n), popup))
    monkeypatch.setattr(driver, "execute", lambda *args: calls.append("applied") or "review")
    answers = iter((True, False))
    monkeypatch.setattr(desktop, "confirm", lambda _: next(answers))
    assert request(client, Wire(), "apply", target)["error"] == "denied"
    assert calls == ["ExampleWX", "close"]
    monkeypatch.setattr(desktop, "confirm", lambda _: True)
    assert request(client, Wire(), "apply", target)["data"] == "review"
    assert calls == ["ExampleWX", "close", "ExampleWX", "applied"]


def test_data_projection_and_read_only_requests():
    def requests(**kwargs):
        assert kwargs == {"verify": False, "limit": 0, "clear": False, "close_weixin": False}
        return ["用户请求", "测试" * 800]

    def sessions(**kwargs):
        assert kwargs == {"chat_only": True, "close_weixin": False}
        return [("群聊", "周二", "讨论")]

    wx = SimpleNamespace(
        Contacts=SimpleNamespace(check_new_friends=requests),
        Messages=SimpleNamespace(dump_sessions=sessions),
    )
    result = driver.execute(wx, "requests", {})
    assert result[0] == {"text": "用户请求"} and len(result[1]["text"]) == 500
    assert driver.execute(wx, "inbox", {}) == [{"name": "群聊", "time": "周二", "preview": "讨论"}]


def test_sdk_failures_never_export_private_text(client, monkeypatch, capsys):
    request(client, Wire(), "identify")

    def error(*args):
        print("sensitive example")
        raise RuntimeError("sensitive example")

    monkeypatch.setattr(driver, "execute", error)
    wire = Wire()
    assert request(client, wire, "history", PERSON) == {"ref": REF, "error": "interrupted"}
    assert "sensitive" not in repr(wire.log)
    assert "sensitive" not in capsys.readouterr().out


def test_identity_uses_one_labeled_visible_id_and_does_not_expose_it(monkeypatch):
    labels = SimpleNamespace(Special_Labels=SimpleNamespace(WxNum="微信号："))
    monkeypatch.setitem(sys.modules, "pyweixin.Uielements", labels)
    inputs = ["模拟昵称", "微信号：", "Demo_Wx", "地区", "城市"]
    closed = []
    pane = SimpleNamespace(
        close=lambda: closed.append(True),
        descendants=lambda **_: [SimpleNamespace(window_text=lambda s=s: s) for s in inputs],
    )
    nav = SimpleNamespace(open_my_profile=lambda **_: (pane, None))
    wx = SimpleNamespace(Navigator=nav)
    assert (
        driver.account_code(wx, SALT) == hashlib.sha256((SALT + "\0Demo_Wx").encode()).hexdigest()
    )
    inputs.extend(["微信号：", "Demo_Wx2"])
    with pytest.raises(driver.DesktopIssue, match="identity"):
        driver.account_code(wx, SALT)
    assert len(closed) == 2


def test_text_send_refuses_existing_draft_or_changed_chat(monkeypatch):
    monkeypatch.setitem(
        sys.modules,
        "pyweixin.Uielements",
        SimpleNamespace(
            Edits=SimpleNamespace(CurrentChatEdit={"control_type": "Edit"}),
            Texts=SimpleNamespace(CurrentChatNameText={"control_type": "Text"}),
        ),
    )
    monkeypatch.setattr(driver, "desktop_window", lambda: SimpleNamespace(handle=7))
    wx = SimpleNamespace(Tools=SimpleNamespace(is_group_chat=lambda w: False))
    changed, values, calls = [False], ["未发送的草稿"], []
    controls = {
        "Text": SimpleNamespace(
            exists=lambda **_: True, window_text=lambda: "其他人" if changed[0] else "测试老师"
        ),
        "Edit": SimpleNamespace(
            exists=lambda **_: True, get_value=lambda: values[-1], set_edit_text=values.append
        ),
        "Button": SimpleNamespace(
            exists=lambda **_: True,
            is_enabled=lambda: True,
            wrapper_object=lambda: SimpleNamespace(invoke=lambda: calls.append(True)),
        ),
    }
    w = SimpleNamespace(handle=7, child_window=lambda control_type, **_: controls[control_type])
    with pytest.raises(driver.DesktopIssue, match="draft"):
        driver.send_text(wx, w, "user", "测试老师", "内容")
    assert not calls and values == ["未发送的草稿"]
    values.append("")
    with pytest.raises(driver.DesktopIssue, match="target"):
        driver.send_text(wx, w, "group", "测试老师", "内容")
    driver.send_text(wx, w, "user", "测试老师", "新内容")
    assert calls == [True] and values[-1] == "新内容"
    values.append("")
    changed[0] = True
    with pytest.raises(driver.DesktopIssue, match="target"):
        driver.send_text(wx, w, "user", "测试老师", "不应发送")
    assert calls == [True] and values[-1] == ""


def test_component_lock_hash_and_safe_extraction(tmp_path, monkeypatch):
    entries = json.loads(setup.LOCK.read_text(encoding="utf-8"))
    assert len(entries) == len({i["name"] for i in entries})
    assert all(i["url"].startswith("https://files.pythonhosted.org/packages/") for i in entries)
    assert any(i["name"].startswith("pywechat127-1.9.8-") for i in entries)
    for name in ["../example", "C:/test", "AUX.txt", "folder/con", "sub\\file", "/tmp/file"]:
        with pytest.raises(ValueError):
            setup.destination(tmp_path, name)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("example/__init__.py", "x=1")
        z.writestr("skip.pth", "skip")
    data = buf.getvalue()
    spec = {"name": "example.whl", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    with pytest.raises(ValueError):
        setup.install(tmp_path, spec, data + b"x")
    lock = tmp_path / "lock.json"
    lock.write_text(json.dumps([spec]), encoding="ascii")
    monkeypatch.setattr(setup, "LOCK", lock)
    folder = setup.provision(tmp_path, lambda item: data)
    assert (folder / "example" / "__init__.py").read_bytes() == b"x=1" and not (
        folder / "skip.pth"
    ).exists()
    assert setup.provision(tmp_path, lambda item: pytest.fail("unexpected download")) == folder
