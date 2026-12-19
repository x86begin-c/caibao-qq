"""Pinned Windows runtimes. No URL or executable is accepted from the web console."""

import hashlib
import http.client
import os
import ssl
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from scripts import windows_qq as qq
from scripts import windows_runtime as kit


@dataclass(frozen=True)
class Package:
    name: str
    size: int
    sha256: str
    urls: tuple[str, ...]


@dataclass(frozen=True)
class Edition:
    label: str
    base: Package
    program: str
    overlay: Package | None = None
    username: str = ""
    client: str = "9.9.31-49738"


BASE = Package(
    kit.ARCHIVE,
    124162399,
    "77397ac38d66f46383e48f08f35d5f9d37ec575c22069f62d6c600e73b4521ed",
    tuple(
        f"https://github.com/{repo}/releases/download/v4.18.42/{kit.ARCHIVE}"
        for repo in (
            "XueyuanPang-Google/NapCatQQ",
            "kongdaokeji/NapCatQQ",
            "juju114514/napcat-mirror",
        )
    ),
)
SHELL = Package(
    "NapCat.Shell-4.20.0.zip",
    35998041,
    "c91290e46ed8ee9f02bb4654687f44e8e99c15fc6d94ec2076fc396df671d497",
    ("https://github.com/laowumdzz/NapCatQQ-Latest/releases/download/v4.20.0/NapCat.Shell.zip",),
)
M_PACKAGE = Package(
    "NapCat-M-4.18.45.Windows.Node.zip",
    124175008,
    "a001d8694226b9503c5cbf637be6976a6a84c6717494e4766475ece17f1e0db8",
    (
        "https://github.com/Ming-QWQ520/NapCatQQ-M/releases/download/v4.18.45/NapCat.Shell.Windows.Node.zip",
    ),
)
CLIENT = Package(
    "QQ_9.9.38_261207_x64_01.exe",
    334427824,
    "5696a689401cfd722d9e2e6008e887e19c26b95420b198c06b7d982f57c279d7",
    (
        "https://media.githubusercontent.com/media/laowumdzz/NapCatQQ-Latest/"
        "0b9d88c7c2f28ad40f8492a97c0e17a743984886/install_package/QQ_9.9.38_261207_x64_01.exe",
    ),
)
TOOL = Package(
    "7-zip.commandline.25.1.0.nupkg",
    1817218,
    "ff4901e41cecf902c2d49b06cc836a2cb170d09ab934dc9e5d2fc5bfed7878a9",
    (
        "https://api.nuget.org/v3-flatcontainer/7-zip.commandline/25.1.0/7-zip.commandline.25.1.0.nupkg",
    ),
)
# The program fingerprint covers every selected filename and its content after import.
WHALE = Edition(
    "NapCat 4.18.42 · 小鲸鱼同版",
    BASE,
    "3803d9f04e60f4f268cde3fa9447eb743feb49f27048fe429a9aa1c709dd5324",
)
COMMUNITY = Edition(
    "NapCat 4.20.0 · 社区版",
    BASE,
    "40cdfbc10ab8a66e94fd6ba4c1192b62926297e89ffe7b4b37d45690d941b0a8",
    SHELL,
)
STACK = Edition(
    "NapCat-M 4.18.45 · 社区版",
    M_PACKAGE,
    "040965f950b0aec6945965d4744602e1010c0147e2307027dcb3e67804aeea47",
    username="napcat",
)
LATEST = Edition(
    "NapCat 4.20.0 · 新版客户端",
    BASE,
    "c7ad3fb4f8c4c1497d70fd86fee971fbd3f79a562e45c205d58be68509f50e9f",
    SHELL,
    client=qq.VERSION,
)
EDITIONS = {"whale": WHALE, "latest": LATEST, "community": COMMUNITY, "m": STACK}
PACKAGES = "qq-packages"
LOCAL = "whale"
_ALLOWED = frozenset(
    {
        "github.com",
        "release-assets.githubusercontent.com",
        "objects.githubusercontent.com",
        "media.githubusercontent.com",
        "api.nuget.org",
    }
)


def identify(program: Path | None) -> Edition | None:
    if program is not None:
        for edition in EDITIONS.values():
            if program.name == "program-" + edition.program:
                return edition
    return None


def trusted_url(url):
    try:
        parsed = urlsplit(url)
        if (
            parsed.scheme == "https"
            and parsed.hostname in _ALLOWED
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
            and not parsed.fragment
            and "\\" not in url
            and not any(ord(c) < 32 for c in url)
        ):
            return
    except ValueError:
        pass
    raise kit.RuntimeIssue("下载地址不在允许的 GitHub 或 NuGet 来源内，已停止。")


class ReleaseRedirect(urllib.request.HTTPRedirectHandler):
    max_redirections = 5

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        trusted_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def verify(path, package):
    if (
        not path.is_file()
        or kit.linked(path)
        or path.stat().st_size != package.size
        or kit.checksum(path) != package.sha256
    ):
        raise kit.RuntimeIssue(
            f"{package.name} 与已核验的版本不符，未运行。请重新核对原始文件和 SHA-256。"
        )
    return path


def transfer(url, package, destination, on_progress=None):
    trusted_url(url)
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ssl.create_default_context()), ReleaseRedirect()
    )
    req = urllib.request.Request(
        url, headers={"User-Agent": "Caibao-Windows", "Accept-Encoding": "identity"}
    )
    if on_progress:
        on_progress(0)
    with opener.open(req, timeout=40) as response:
        trusted_url(response.geturl())
        if response.status != 200:
            raise OSError("Unavailable release")
        length = response.headers.get("Content-Length")
        if length is not None and length.strip() != str(package.size):
            raise kit.RuntimeIssue("下载文件的大小不符，未运行。请核实下载来源。")
        digest = hashlib.sha256()
        total = 0
        progress = 0
        started = time.monotonic()
        with destination.open("xb") as out:
            while chunk := response.read(512 * 1024):
                if time.monotonic() - started > 1800:
                    raise TimeoutError()
                total += len(chunk)
                if total > package.size:
                    raise kit.RuntimeIssue("下载超出预期大小，已停止。")
                out.write(chunk)
                digest.update(chunk)
                if on_progress:
                    on_progress(total * 100 // package.size)
                if total * 10 // package.size > progress:
                    progress = total * 10 // package.size
                    print(f"  {package.name}　{progress * 10}%", flush=True)
        if total != package.size or digest.hexdigest() != package.sha256:
            raise kit.RuntimeIssue("QQ 组件下载不完整或 SHA-256 不符，未运行。")


def acquire(package, root, cache, *, online, on_progress=None):
    """Local bundle wins. A corrupt embedded file never falls back to a download."""
    bundled = root / PACKAGES / package.name
    saved = cache / package.name
    for option in (bundled, saved):
        if option.exists():
            return verify(option, package)
    raw = root / package.name
    if (
        raw.is_file()
        and not kit.linked(raw)
        and raw.stat().st_size == package.size
        and kit.checksum(raw) == package.sha256
    ):
        return raw
    if not online:
        raise kit.RuntimeIssue(f"离线包缺少 {package.name}，请完整解压后再试。")
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    for index, url in enumerate(package.urls, 1):
        print(f"正在获取 {package.name}　来源 {index}/{len(package.urls)}", flush=True)
        with tempfile.TemporaryDirectory(dir=cache, prefix="fetch-") as temp:
            stage = Path(temp) / "download"
            try:
                transfer(url, package, stage, on_progress)
            except urllib.error.HTTPError as exc:
                exc.close()
                continue
            except (
                urllib.error.URLError,
                http.client.HTTPException,
                TimeoutError,
                ConnectionError,
            ):
                continue
            # Do not silently retry a hash failure against another host.
            verify(stage, package)
            os.replace(stage, saved)
            return saved
    raise kit.RuntimeIssue("无法连接发行文件，请检查网络或使用离线整合包。已有账号数据未更改。")


def bundled(root):
    return (root / PACKAGES).is_dir()


def ready_offline(edition, root, store):
    """Show an accurate consent prompt for a one-version archive, cache or upgrade."""
    if (store / ("program-" + edition.program)).exists():
        return True

    def present(package):
        return any((base / PACKAGES / package.name).exists() for base in (root, store.parent))

    if edition.overlay and not present(edition.overlay):
        return False
    if edition.client == qq.VERSION and not (
        any((base / PACKAGES / qq.FOLDER).exists() for base in (root, store.parent))
        or (present(CLIENT) and present(TOOL))
    ):
        return False
    return present(edition.base) or (
        edition.base == BASE
        and (
            (root / PACKAGES / LOCAL).exists()
            or (edition.overlay is not None and (store / ("program-" + WHALE.program)).exists())
        )
    )


def local_whale(root):
    folder = root / PACKAGES / LOCAL
    if folder.exists():
        if kit.linked(folder) or not folder.is_dir() or kit.fingerprint(folder) != WHALE.program:
            raise kit.RuntimeIssue("离线包中的小鲸鱼程序文件已变化，请重新核对。")
        return folder
    return None


def client_folder(root, store, *, online):
    """Prefer verified unpacked client files. Never use another user's live QQ directory."""
    cache = store.parent / PACKAGES
    for folder in (
        root / PACKAGES / qq.FOLDER,
        cache / qq.FOLDER,
        store / ("program-" + LATEST.program),
    ):
        if folder.exists():
            return qq.verify(folder)
    installer = acquire(CLIENT, root, cache, online=online)
    tool = acquire(TOOL, root, cache, online=online)
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    return qq.unpack(installer, tool, cache)


def prepare(edition, root, store, *, online, on_progress=None):
    cache = store.parent / PACKAGES
    active = store / ("program-" + edition.program)
    if active.exists():
        return kit.activate_existing(store, edition.program)
    original = local_whale(root) if edition.base == BASE else None
    if original is None and edition.overlay:
        # Reuse only the checked native QQ files from this installation.
        old = store / ("program-" + WHALE.program)
        if old.is_dir() and kit.fingerprint(old) == WHALE.program:
            original = old
    source = original or acquire(edition.base, root, cache, online=online, on_progress=on_progress)
    shell = None
    if edition.overlay:
        path = acquire(edition.overlay, root, cache, online=online)
        shell = (path, edition.overlay.sha256)
    client = None
    if edition.client == qq.VERSION:
        client = client_folder(root, store, online=online)
    print("正在核验并安装 QQ", edition.client, edition.label, flush=True)
    return kit.install(
        source,
        store,
        approved=WHALE.program if original else edition.base.sha256,
        shell=shell,
        client_files=qq.client_files(client) if client else None,
        expected=edition.program,
    )
