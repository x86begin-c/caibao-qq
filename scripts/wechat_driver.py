"""Local, interactive Windows adapter for the pywechat project's pyweixin module.

Only public desktop controls are used. The diagnostic path never activates a window.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import re
import sys


class DesktopIssue(Exception):
    """A short, fixed reason. Do not return SDK tracebacks or window contents."""


def driver():
    if sys.platform != "win32":
        raise DesktopIssue("windows")
    if importlib.metadata.version("pywechat127") != "1.9.8":
        raise DesktopIssue("sdk")
    import pyautogui
    import pyweixin

    # Upstream changes this process-wide default on import. Keep the corner stop.
    pyautogui.FAILSAFE = True
    pyweixin.GlobalConfig.close_weixin = False
    return pyweixin


def desktop_window():
    import psutil
    import win32gui
    import win32process
    from pywinauto import Desktop

    candidates = []

    def inspect(hwnd, _):
        if win32gui.GetWindowText(hwnd) not in {"微信", "Weixin"}:
            return
        if not win32gui.GetClassName(hwnd).startswith("Qt"):
            return
        pid = win32process.GetWindowThreadProcessId(hwnd)[1]
        try:
            if psutil.Process(pid).name().lower() == "weixin.exe":
                candidates.append(hwnd)
        except psutil.Error:
            pass

    win32gui.EnumWindows(inspect, None)
    if not candidates:
        raise DesktopIssue("window")
    visible = [h for h in candidates if win32gui.IsWindowVisible(h) and not win32gui.IsIconic(h)]
    if not visible:
        raise DesktopIssue("hidden")
    if len(visible) > 1:
        raise DesktopIssue("multiple")
    hwnd = visible[0]
    root = Desktop(backend="uia").window(handle=hwnd)
    if root.class_name() == "mmui::LoginWindow":
        raise DesktopIssue("login")
    if root.class_name() != "mmui::MainWindow":
        raise DesktopIssue("inaccessible")
    if not root.child_window(control_type="ToolBar").exists(timeout=1):
        raise DesktopIssue("inaccessible")
    # The pinned Navigator searches this exact window type.
    native_class = "Qt51514QWindowIcon"
    if win32gui.GetClassName(hwnd) != native_class:
        raise DesktopIssue("version")
    if (
        win32gui.FindWindow(native_class, "微信") or win32gui.FindWindow(native_class, "Weixin")
    ) != hwnd:
        raise DesktopIssue("multiple")
    return root


def diagnose():
    """No personal details, titles, paths or account identifiers in this response."""
    status = {"client": "", "sdk": "", "state": "sdk"}
    try:
        wx = driver()
        status["sdk"] = importlib.metadata.version("pywechat127")
        status["state"] = "missing"
        version = wx.Tools.get_weixin_version()
        if not re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", version or ""):
            return status
        status["client"] = version
        if tuple(map(int, version.split("."))) < (4, 1, 6, 0) or not version.startswith("4."):
            raise DesktopIssue("version")
        if not wx.Tools.is_weixin_running():
            raise DesktopIssue("closed")
        status["state"] = "inaccessible"
        desktop_window()
        status["state"] = "ready"
    except DesktopIssue as exc:
        status["state"] = str(exc)
    except Exception:
        pass
    return status


def account_code(wx, salt):
    """Compare only the visible 'Weixin ID' field, never cached profile directories."""
    from pyweixin.Uielements import Special_Labels

    card, _ = wx.Navigator.open_my_profile(is_maximize=False)
    try:
        items = [t.window_text().strip() for t in card.descendants(control_type="Text")]
        labels = {"微信号", "微信 ID", "Weixin ID", Special_Labels.WxNum.rstrip("：: ")}
        matches = [items[i + 1] for i, s in enumerate(items[:-1]) if s.rstrip("：: ") in labels]
        if len(matches) != 1 or not re.fullmatch(r"[a-zA-Z0-9_-]{4,64}", matches[0]):
            raise DesktopIssue("identity")
        return hashlib.sha256((salt + "\0" + matches[0]).encode()).hexdigest()
    finally:
        card.close()


def check_dialog(wx, window, kind, name):
    from pyweixin.Uielements import Texts

    if desktop_window().handle != window.handle:
        raise DesktopIssue("target")
    title = window.child_window(**Texts.CurrentChatNameText)
    if not title.exists(timeout=2) or title.window_text() != name:
        raise DesktopIssue("target")
    if wx.Tools.is_group_chat(window) != (kind == "group"):
        raise DesktopIssue("target")


def prepare_dialog(wx, kind, name):
    window = wx.Navigator.open_dialog_window(friend=name, search_pages=0, is_maximize=False)
    check_dialog(wx, window, kind, name)
    return window


def send_text(wx, window, kind, name, body):
    """Send only through controls in the checked conversation, without global keys."""
    from pyweixin.Uielements import Edits

    check_dialog(wx, window, kind, name)
    edit = window.child_window(**Edits.CurrentChatEdit)
    send = window.child_window(
        control_type="Button", title_re=r"^(?:发送|傳送|Send)(?:\s*\([Ss]\))?$"
    )
    if not (edit.exists(timeout=1) and send.exists(timeout=1)):
        raise DesktopIssue("unsupported")
    if edit.get_value() != "":
        raise DesktopIssue("draft")
    edit.set_edit_text(body)
    check_dialog(wx, window, kind, name)
    if edit.get_value().replace("\r\n", "\n") != body or not send.is_enabled():
        raise DesktopIssue("draft")
    send.wrapper_object().invoke()


def prepare_application(wx, name):
    """Find one profile. Leave the result visible for a second local confirmation."""
    from pyweixin.Uielements import Buttons, Groups, Windows
    from pywinauto import Desktop

    current = desktop_window()
    root = Desktop(backend="uia")
    if root.window(**Windows.VerifyFriendWindow).exists(timeout=0.3) or root.window(
        **Windows.AddFriendWindow
    ).exists(timeout=0.3):
        raise DesktopIssue("panel")
    popup, window = wx.Navigator.open_add_friend_panel(is_maximize=False)
    if window.handle != current.handle or popup.process_id() != current.process_id():
        raise DesktopIssue("target")
    try:
        edit = popup.child_window(control_type="Edit")
        edit.set_edit_text(name)
        if edit.get_value() != name:
            raise DesktopIssue("target")
        edit.type_keys("{ENTER}")
        view = popup.child_window(**Groups.ContactProfileViewGroup)
        add = view.child_window(**Buttons.AddToContactsButton)
        if not add.exists(timeout=5):
            raise DesktopIssue("notfound")
        return (current.handle, popup, edit, add.wrapper_object())
    except Exception:
        popup.close()
        raise


def submit_application(prepared, name, body):
    """Click only the reviewed profile in the original process, after the server grant."""
    from pyweixin.Uielements import Buttons, Windows
    from pywinauto import Desktop

    if not prepared:
        raise DesktopIssue("target")
    handle, popup, edit, add = prepared
    main = desktop_window()
    dialog = Desktop(backend="uia").window(**Windows.VerifyFriendWindow)
    if (
        main.handle != handle
        or edit.get_value() != name
        or add.process_id() != main.process_id()
        or not add.is_visible()
        or dialog.exists(timeout=0.3)
    ):
        raise DesktopIssue("target")
    add.invoke()
    if not dialog.exists(timeout=4) or dialog.process_id() != main.process_id():
        raise DesktopIssue("unsupported")
    if body:
        draft = dialog.child_window(control_type="Edit", found_index=0)
        draft.set_edit_text(body)
        if draft.get_value().replace("\r\n", "\n") != body:
            raise DesktopIssue("draft")
    button = dialog.child_window(**Buttons.ConfirmButton)
    if not button.is_enabled() or desktop_window().handle != handle:
        raise DesktopIssue("target")
    button.wrapper_object().invoke()
    if not dialog.exists(timeout=0.4) and popup.exists(timeout=0.2):
        popup.close()


def open_group_picker(wx):
    """Open the visible group picker only. Selection and invitations stay in WeChat."""
    from pyweixin.Uielements import Buttons, Lists

    window = wx.Navigator.open_weixin(is_maximize=False)
    if window.handle != desktop_window().handle:
        raise DesktopIssue("target")
    quick = window.child_window(**Buttons.QuickActionsButton)
    actions = window.child_window(**Lists.QuickActionsList)
    if not actions.exists(timeout=0.2):
        quick.wrapper_object().invoke()
    if not actions.exists(timeout=2):
        raise DesktopIssue("unsupported")
    name = Buttons.CerateGroupChatButton["title"]
    matches = [
        item
        for item in actions.children()
        if item.window_text().strip() == name and item.is_visible()
    ]
    if len(matches) != 1 or window.handle != desktop_window().handle:
        raise DesktopIssue("unsupported")
    matches[0].click_input()
    return "review"


def chat_setting(wx, window, kind, name, op):
    """Toggle one named control. Leave the fold-chat preference untouched."""
    from pyweixin.Uielements import Buttons, CheckBoxes

    pane, main = wx.Navigator.open_chatinfo(friend=name, is_maximize=False, search_pages=0)
    if main.handle != window.handle:
        raise DesktopIssue("target")
    check_dialog(wx, main, kind, name)
    spec = (
        CheckBoxes.PinChatCheckBox
        if op in {"pin", "unpin"}
        else CheckBoxes.MuteNotificationsCheckBox
    )
    checkbox = pane.child_window(**spec)
    desired = int(op in {"pin", "mute"})
    if not checkbox.exists(timeout=1):
        raise DesktopIssue("unsupported")
    if checkbox.get_toggle_state() != desired:
        checkbox.wrapper_object().toggle()
    if checkbox.get_toggle_state() != desired:
        raise DesktopIssue("interrupted")
    main.child_window(**Buttons.ChatInfoButton).wrapper_object().invoke()


def short(value, limit):
    return value[:limit] if isinstance(value, str) else ""


def execute(wx, op, params, window=None):
    """Fixed pyweixin 4.x entry points. No code, shell, file or URL supplied by a peer."""
    if op == "picker":
        return open_group_picker(wx)
    if op == "friends":
        return wx.Contacts.get_friends_info(close_weixin=False)
    if op == "groups":
        return wx.Contacts.get_groups_info(close_weixin=False)
    if op == "requests":
        entries = wx.Contacts.check_new_friends(
            verify=False, limit=0, clear=False, close_weixin=False
        )
        return [{"text": short(item, 500)} for item in entries[:100]]
    if op == "inbox":
        sessions = wx.Messages.dump_sessions(chat_only=True, close_weixin=False)
        return [
            {"name": short(name, 128), "time": short(stamp, 64), "preview": short(preview, 500)}
            for name, stamp, preview in sessions[:500]
        ]
    name = params["name"]
    kind = params["kind"]
    if op == "apply":
        submit_application(window, name, params["body"])
        return "review"
    if window is None:
        raise DesktopIssue("target")
    check_dialog(wx, window, kind, name)
    if op in {"members", "common"}:
        result = (
            wx.Contacts.get_groupMembers_info(group=name, close_weixin=False)
            if op == "members"
            else wx.FriendSettings.get_common_groups(friend=name, close_weixin=False)
        )
        check_dialog(wx, window, kind, name)
        return result
    if op == "history":
        result = wx.Messages.pull_messages(friend=name, number=20, close_weixin=False)
        check_dialog(wx, window, kind, name)
        return [
            {
                "sender": short(m.get("消息发送人"), 128),
                "text": short(m.get("消息内容"), 2000),
                "type": short(m.get("消息类型"), 64),
            }
            for m in result[:20]
        ]
    if op == "send":
        send_text(wx, window, kind, name, params["body"])
    elif op in {"pin", "unpin", "mute", "unmute"}:
        chat_setting(wx, window, kind, name, op)
    elif op in {"star", "unstar"}:
        wx.FriendSettings.star_friend(friend=name, state=int(op == "star"), close_weixin=False)
    elif op != "open":
        raise DesktopIssue("unsupported")
    return "review"


if __name__ == "__main__" and sys.argv[1:] == ["--check"]:
    print(json.dumps(diagnose()))
