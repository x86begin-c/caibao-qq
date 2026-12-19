"""Local Windows password dialog for one explicit Icalingua++ login.

Started only by the account process with private input/output pipes. This
module never sees a web request, loads app configuration, or opens a network
connection. The password stays in this short-lived process. The SDK accepts a
16-byte password digest, which must also be treated as a secret.
"""

import ctypes
import hashlib
import os
import re
import struct
import sys
import time
from ctypes import wintypes as win

SUBMIT, CANCEL, SECRET = 1, 2, 100
LIMIT = 128
LIFETIME = 120
WM_INITDIALOG, WM_COMMAND, WM_TIMER, WM_CLOSE = 0x110, 0x111, 0x113, 0x10


def template(qq: str) -> bytes:
    """Standard DLGTEMPLATE. All positions are in font-relative dialog units."""
    if not re.fullmatch("[1-9][0-9]{4,9}", qq) or int(qq) > 0xFFFFFFFF:
        raise ValueError("Invalid account")

    def wide(value):
        return (value + "\0").encode("utf-16-le")

    # A normal app dialog with its own title. Never prompt for Windows credentials.
    controls = [
        (0x82, 0, 16, 13, 266, 15, 10, f"个人 QQ  ·  {qq}"),
        (0x82, 0, 16, 32, 266, 12, 11, "QQ 密码"),
        # WS_TABSTOP | WS_BORDER | ES_PASSWORD | ES_AUTOHSCROLL
        (0x81, 0x008100A0, 16, 47, 266, 20, SECRET, ""),
        (
            0x82,
            0,
            16,
            76,
            266,
            33,
            12,
            "通过第三方组件 Icalingua++ 登录，财宝不保存密码。\r\n"
            "请核对 QQ 号，仅在本人发起登录时填写。",
        ),
        (0x80, 0x10000, 148, 115, 60, 20, CANCEL, "取消"),
        (0x80, 0x10001, 215, 115, 67, 20, SUBMIT, "登录 QQ"),
    ]
    data = bytearray(
        struct.pack("<IIHhhhhHH", 0x80C80AC0, 0x40000, len(controls), 0, 0, 298, 149, 0, 0)
    )
    data += wide("财宝 · Icalingua++ 本机登录") + struct.pack("<H", 10) + wide("Microsoft YaHei UI")
    for cls, style, x, y, w, h, control_id, text in controls:
        data += bytes(-len(data) % 4)  # DLGITEMTEMPLATE must start on a DWORD boundary.
        data += struct.pack(
            "<IIhhhhHHH", 0x50000000 | style, 0, x, y, w, h, control_id, 0xFFFF, cls
        )
        data += wide(text) + b"\0\0"
    return bytes(data)


def prompt(qq, pipe):
    def api(dll, name, result, *args):
        func = getattr(ctypes.WinDLL(dll, use_last_error=True), name)
        func.argtypes, func.restype = args, result
        return func

    hwnd, uint, int32 = win.HWND, win.UINT, ctypes.c_int
    signed, unsigned = ctypes.c_ssize_t, ctypes.c_size_t
    void = ctypes.c_void_p
    proc_type = ctypes.WINFUNCTYPE(signed, hwnd, uint, unsigned, signed)
    show = api(
        "user32", "DialogBoxIndirectParamW", signed, win.HANDLE, void, hwnd, proc_type, signed
    )
    end = api("user32", "EndDialog", win.BOOL, hwnd, signed)
    item = api("user32", "GetDlgItem", hwnd, hwnd, int32)
    focus = api("user32", "SetFocus", hwnd, hwnd)
    send = api("user32", "SendMessageW", signed, hwnd, uint, unsigned, signed)
    read = api("user32", "GetWindowTextW", int32, hwnd, win.LPWSTR, int32)
    clear = api("user32", "SetWindowTextW", win.BOOL, hwnd, win.LPCWSTR)
    timer = api("user32", "SetTimer", unsigned, hwnd, unsigned, uint, void)
    alive = api("kernel32", "PeekNamedPipe", win.BOOL, win.HANDLE, void, uint, void, void, void)
    instance = api("kernel32", "GetModuleHandleW", win.HANDLE, win.LPCWSTR)(None)
    deadline = time.monotonic() + LIFETIME
    secret = ctypes.create_unicode_buffer(LIMIT + 2)
    result = None

    @proc_type
    def handler(window, message, wparam, _):
        nonlocal result
        try:
            if message == WM_INITDIALOG:
                edit = item(window, SECRET)
                if not edit or not timer(window, 1, 500, None):
                    return end(window, -1)
                send(edit, 0xC5, LIMIT + 1, 0)  # EM_SETLIMITTEXT, never submit a truncated value
                focus(edit)
                return 0
            if message == WM_TIMER:
                if time.monotonic() >= deadline or not alive(pipe, None, 0, None, None, None):
                    return end(window, CANCEL)
                return 1
            if message == WM_CLOSE or (message == WM_COMMAND and wparam & 0xFFFF == CANCEL):
                return end(window, CANCEL)
            if message != WM_COMMAND or wparam & 0xFFFF != SUBMIT:
                return 0
            if time.monotonic() >= deadline or not alive(pipe, None, 0, None, None, None):
                return end(window, CANCEL)
            edit = item(window, SECRET)
            try:
                length = read(edit, secret, len(secret))
                if not 0 < length <= LIMIT:
                    focus(edit)
                    send(edit, 0xB1, 0, -1)  # EM_SETSEL
                    return 1
                # Match Icalingua++ LoginView and Client.login(Uint8Array).
                # Only for SDK interoperability, never a password storage scheme.
                result = hashlib.md5(secret.value.encode("utf-8")).digest()
                clear(edit, "")
                return end(window, SUBMIT)
            finally:
                ctypes.memset(secret, 0, ctypes.sizeof(secret))
        except Exception:
            return end(window, -1)

    dialog = ctypes.create_string_buffer(template(qq))
    outcome = show(instance, dialog, None, handler, 0)
    if outcome == CANCEL:
        return None
    if outcome != SUBMIT or not result:
        raise OSError("Cannot display the local login dialog")
    return result


def main():
    if os.name != "nt" or len(sys.argv) != 2:
        return 1
    import msvcrt

    kind = ctypes.WinDLL("kernel32").GetFileType
    kind.argtypes, kind.restype = [win.HANDLE], win.DWORD
    pipe = msvcrt.get_osfhandle(0)
    if kind(pipe) != 3 or kind(msvcrt.get_osfhandle(1)) != 3:  # FILE_TYPE_PIPE
        return 1
    if sys.stdin.buffer.read(1) != b"\x01":
        return 1
    value = prompt(sys.argv[1], pipe)
    if value is None:
        return 2
    sys.stdout.buffer.write(value)
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(1)
