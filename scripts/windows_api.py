"""Small Windows-only wrappers for local file selection and owned child processes."""

import ctypes
import os
from ctypes import wintypes as win
from pathlib import Path

SIZE_T = ctypes.c_size_t
HANDLE = win.HANDLE
LPVOID = ctypes.c_void_p


def _call(library, name, result, *params):
    fn = getattr(ctypes.WinDLL(library, use_last_error=True), name)
    fn.restype = result
    fn.argtypes = list(params)
    return fn


def ask(text, caption="财宝 · 个人 QQ", *, cancel=False):
    # Enter alone must never authorize installing or copying third-party programs.
    box = _call("user32", "MessageBoxW", ctypes.c_int, HANDLE, win.LPCWSTR, win.LPCWSTR, win.UINT)
    code = box(None, text, caption, 0x10020 | (0x203 if cancel else 0x104))
    return {6: True, 7: False}.get(code)


class FileDialog(ctypes.Structure):
    _fields_ = [
        ("lStructSize", win.DWORD),
        ("owner", HANDLE),
        ("instance", HANDLE),
        ("filters", win.LPCWSTR),
        ("custom", win.LPWSTR),
        ("max_custom", win.DWORD),
        ("filter_index", win.DWORD),
        ("file", win.LPWSTR),
        ("length", win.DWORD),
        ("file_title", win.LPWSTR),
        ("title_length", win.DWORD),
        ("initial_dir", win.LPCWSTR),
        ("title", win.LPCWSTR),
        ("flags", win.DWORD),
        ("offset", win.WORD),
        ("extension", win.WORD),
        ("default_ext", win.LPCWSTR),
        ("user_data", SIZE_T),
        ("hook", LPVOID),
        ("template", win.LPCWSTR),
        ("reserved", LPVOID),
        ("size_reserved", win.DWORD),
        ("flags_ex", win.DWORD),
    ]


def browse():
    text = ctypes.create_unicode_buffer(32768)
    obj = FileDialog()
    obj.lStructSize = ctypes.sizeof(obj)
    obj.title = "选择获许可的 Windows Node ZIP 或已安装目录中的 node.exe"
    obj.filters = "QQ 运行环境 (*.zip, node.exe)\x00*.zip;node.exe\x00\x00"
    obj.filter_index = 1
    obj.file = ctypes.cast(text, win.LPWSTR)
    obj.length = len(text)
    # Preserve current directory. Only an existing local file can be selected.
    obj.flags = 0x80000 | 0x1000 | 0x800 | 0x8
    choose = _call("comdlg32", "GetOpenFileNameW", win.BOOL, ctypes.POINTER(FileDialog))
    if choose(ctypes.byref(obj)):
        return Path(text.value)
    error = _call("comdlg32", "CommDlgExtendedError", win.DWORD)()
    if error:
        raise OSError("Windows 无法打开文件选择器，请将运行包拖到启动脚本上。")
    return None


class BasicLimits(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_int64),
        ("job_time", ctypes.c_int64),
        ("flags", win.DWORD),
        ("min_ws", SIZE_T),
        ("max_ws", SIZE_T),
        ("max_processes", win.DWORD),
        ("affinity", SIZE_T),
        ("priority", win.DWORD),
        ("scheduling", win.DWORD),
    ]


class ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("basic", BasicLimits),
        ("io_counters", ctypes.c_uint64 * 6),
        ("memory", SIZE_T * 4),
    ]


class ProcessGroup:
    """One job object for this launcher's own child processes, never existing desktop QQ."""

    def __init__(self):
        self.close_handle = _call("kernel32", "CloseHandle", win.BOOL, HANDLE)
        self.job = _call("kernel32", "CreateJobObjectW", HANDLE, LPVOID, win.LPCWSTR)(None, None)
        if not self.job:
            raise ctypes.WinError(ctypes.get_last_error())
        options = ExtendedLimits()
        options.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        set_info = _call(
            "kernel32", "SetInformationJobObject", win.BOOL, HANDLE, ctypes.c_int, LPVOID, win.DWORD
        )
        if not set_info(self.job, 9, ctypes.byref(options), ctypes.sizeof(options)):
            error = ctypes.get_last_error()
            self.close()
            raise ctypes.WinError(error)

    def attach(self, child):
        open_process = _call("kernel32", "OpenProcess", HANDLE, win.DWORD, win.BOOL, win.DWORD)
        assign = _call("kernel32", "AssignProcessToJobObject", win.BOOL, HANDLE, HANDLE)
        # PROCESS_SET_QUOTA | PROCESS_TERMINATE, limited to the subprocess we just spawned.
        process = open_process(0x101, False, child.pid)
        if not process:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not assign(self.job, process):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            self.close_handle(process)

    def close(self):
        if self.job:
            self.close_handle(self.job)
            self.job = None


def exclusive(directory):
    import msvcrt

    file = (directory / "desktop.lock").open("a+b")
    try:
        if not file.tell():
            file.write(b"\0")
            file.flush()
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        file.close()
        raise OSError("财宝已在运行。请回到原窗口，或先关闭后再启动。") from None
    return file


def show_browser(url):
    if os.getenv("CAIBAO_NO_BROWSER") != "1" and not os.getenv("PUBLIC_ORIGIN"):
        try:
            os.startfile(url)
        except OSError:
            print("请在浏览器中打开上面的后台地址。", flush=True)
