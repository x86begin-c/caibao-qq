"""Pinned Windows runtimes. No URL or executable is accepted from the web console."""

import hashlib
import http.client
import os
import ssl
import stat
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


# SHA-256 of each consecutive 2 MiB block of the pinned default archive.
# Old launchers used anonymous fetch-*/download files. Import only a verified
# prefix of this exact package. Never execute a partial file.
_BLOCK = 2 * 1024 * 1024
_BASE_BLOCKS = (
    "f5c017704d6a504abe19fc9a5ac771d19115290144cb6a0dc86560e4affbd9b6",
    "e31d26c30f11ace11eba6519cd9976e2d37cfc02164db2487b8f9505c301f9db",
    "8375eeeca8dca185a71c90df217628b5879b826c89c533dd1d1dd5ead8d6fd11",
    "8948e7ddd238f8bd4a3699075121fffccdd74657753b57ffc059d7a9c216a399",
    "51fdd2971487a788c0fa0dc1b3234e4531d3fe5e97f78fbc5d31a1348d93caa9",
    "35df9f3c258475b975d6c0229275d1c143a9ce711b524b6ed9c1908882f03e76",
    "bae5d3396a1328878330b1d592dd4b06d30202410fe38307d30b8825d31b3595",
    "a7d49669c3c3f977ccc0b62b340c355107bd35b747deccc0afd1fcdf469fac4a",
    "32eba357f880c058e7f798b8062eed769c2af8e7ccf64b68b88b9e011658ff97",
    "d515b3da9418f4f2765534defe84e1b02d3cf18cc0fabcf63954177c9692d245",
    "4c154883a3ee67b746d6465568e9edbfd94813fa548a1e4f412048569213594e",
    "a1cebd71bb711dc2315cb81e75d45c791fb342bb6424e89b13f7953f720888c6",
    "50ad26d84de2021b2d13a1c040c862e8551f0d6bf5af549f5b2e357eccbaf7d3",
    "4b7eea9e81e284bd85e382b40c950bb2c7e8b02fd53d229789514bf9895a4dc3",
    "2186890e90da062e238643e7515b49a4d67dcac14a3178b8c24be5da15609ee3",
    "1df7f68508fde9cd9c61949660372089c9c372caf2374ef78408093537eb9018",
    "99a939ca39c13058053ebe9be9645cc7d9edc635e7983357eca3cb72cb08ea37",
    "106fc55a6af3a0fe713ab6c3042bc3aff1ec7e91acfd831c04ff6530c61eaff6",
    "99b25b7d7ec7d78da408fde0afa2be56a1cf57e45e14c80318b7ce457a407935",
    "b17ae8093e8190d30e9bc585cc487eb841bc9ac0b2040e77c081368535934495",
    "42eb30163c705e0ca9847acf58faed118b0c8e75c0207a4e0d3fc8148c697a02",
    "fa7d0ec39c2cb01218dac118184b0dda194714c4934ad1503a790fddf50d2e21",
    "6d3bc8d24dba819cf7cd6b15b40704881da91c10daa9ae69d20f37bd1ec9611a",
    "a2d58d11c10af0add6fd4cb172e217660251bee8518da54706d5cd4972a557ee",
    "4faef1733b1c57fb7fa12aab452914895bcf1a54c2d311659f7740258f5dfd78",
    "eb0bf110f47ef1baf1817eed10061e50b65a20748f1939db34aa18d9432d0002",
    "82ed9437ac541186954c1e3649dcd168d0fc41f6c9e4e2241b0e7ebbce53dc3b",
    "6bb0dad9a8ed2a7e77ff638941b1c9d69265e09d533545bee582c4a76ab113e3",
    "5e3941a3f2f9b9f886dd59d7a776271ac96af928a9179a59fd9261cfb97f2c8b",
    "afd8160fc24006ffbcbf98ae6d63fffcefe28bcfd80e2a32f2748a1f40738c11",
    "3b595877bdf5a7cbb8934543c76c78ee480ae52d3f704b536d0e51a712be25fa",
    "0fb2c5bdd99028e3d95ee5fc04e738b3bd66a78b20939b769a6c951bee02fa0d",
    "c49936120980cc710800a1cf19cacd497c5ff63787677c30253623af9c359a67",
    "2c8a6414e2041bf7e40302416121afec735dd48bb7a8e39330b746f74d883d68",
    "7681e96a1b27907172ccd7bed223e3a1ebcfad555faff51741c2aa2a6512779a",
    "4f6d1d62608d8da82bf26016ff0c143c3bd397b662d2dead4b4d7ec596564680",
    "6e61d2ead22fed694dbd9c8fcecee99dd3bff5341e27eb1f03d5ec0a06e1d983",
    "a6e553fb6f77c8de1b60ada0f48fe2f78a0becc0ba6dee05d7f73f903bc2d3a3",
    "c9dc26b75424bbfc1f0b1c2f315efa5c0c89d007443ad3c5fb5bc761f9a762b4",
    "bf506e5567d6dc90071ae82888b03efcff0325bff2623b402d052ce897a30d33",
    "e7743a3dbd2d4cb5ad4abac92edb138ce61c2ac357763f4de4645908c3a85ba2",
    "47b68c60c35df04b5d7b12dd6d5071a692a7b23e23ac7365fb458f9619788c1e",
    "fe6935090c015fceecc3a2253ffd9421c72100064426b22b3fe8262cef1ef3e1",
    "b789df4fa2df9d45fc4f14252bf23e2eea72da057905b37a99c73507b30f1117",
    "be7256f968467055c922ce38edb9540417107e9405bc1f07ddc3c5e2dd1282e8",
    "9cbcabc8d4c422aa952b2806b10882e0961c1734d2c1b1769142e834cb18e13a",
    "1d739dc83aed3b6ae03eb0070902964b671479d6f055d08f0c37d9bbd3be7ba5",
    "f9e20847761d1d1ef52b131cf5e6945909094e4b56cdc57bb86b786a51bb907c",
    "6a9cbbf68c1ded6511b6fd09495c22712a53552eac30353b4691064789125166",
    "952759dd5baea1ae58fb92ce25e91db6a33924dae1e37598817fb0d9d49f80c6",
    "3a3275df1f632e2a155a29d4c8f707650ffb6488c97d4601bde08e28e27de3c5",
    "a3415b6af0adc5083525202544aa4294c0373662f52b5dadab1541524b03393d",
    "95b0625431b16e0a9ef1cdf102b7b7ed64616e0df0703dc5cb9f17473c423d81",
    "4d0747287bfe639ea8da964cb4066ad49603054ad810bcaf702d0680b9dcb717",
    "2d0af6940adff3f225bcd8cacc5976823f8a9977c701b98ea8c9556522eee6ca",
    "cb100f8ed8ab59b58bc787c5ef1e1b085157f1f1c00c819f72fe2deed10b37bd",
    "1e7d32af7eedf2500762a75defbfb993401fb1479109a5c3e4cc4a89258fb06a",
    "c8e9b9d2efa1331f9e1fa3347ed3a81d03a43e5c97b962523b61105f01518924",
    "ad4ef70d1e7594b4921f020ef79b5ac1a703b64c7fdbb2ecd9ff5bf1a3908f6a",
    "d1d3bdc02d95b7ad87fa5071176ef83094acaf9118d868dda4e3111fb7665672",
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


def partial_path(cache, package):
    return cache / f"caibao-{package.sha256}.part"


def partial_size(path, package):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return 0
    if (
        kit.linked(path)
        or not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_size > package.size
    ):
        raise kit.RuntimeIssue("下载缓存不是安全的普通文件，已停止写入。")
    return info.st_size


def recover_legacy(cache, package, stage):
    """Recover orphaned, pre-1.8.3 default downloads without touching originals."""
    if package != BASE or stage.exists():
        return
    candidates = []
    for folder in cache.glob("fetch-*"):
        if len(candidates) >= 12:
            break
        path = folder / "download"
        try:
            if kit.linked(folder) or not folder.is_dir():
                continue
            size = partial_size(path, package)
            if size >= min(_BLOCK, package.size):
                candidates.append((size, path))
        except (OSError, kit.RuntimeIssue):
            continue
    # Only a contiguous prefix with pinned block hashes is reusable.
    best, count = None, 0
    for size, path in sorted(candidates, reverse=True):
        if size <= count:
            break
        prefix = 0
        try:
            with path.open("rb") as source:
                for expected in _BASE_BLOCKS:
                    data = source.read(_BLOCK)
                    if hashlib.sha256(data).hexdigest() != expected:
                        break
                    prefix += len(data)
        except OSError:
            continue
        if prefix > count:
            best, count = path, prefix
    if best is None:
        return
    # Never overwrite another file, and re-check each block during the copy.
    with best.open("rb") as source, stage.open("xb") as out:
        for expected in _BASE_BLOCKS:
            data = source.read(_BLOCK)
            if hashlib.sha256(data).hexdigest() != expected:
                break
            out.write(data)


def transfer(url, package, destination, on_progress=None, *, on_transfer=None):
    trusted_url(url)
    offset = partial_size(destination, package)
    size = package.size
    total = offset
    started = time.monotonic()

    def report():
        if on_progress:
            on_progress(total * 100 // size)
        if on_transfer:
            elapsed = max(0.25, time.monotonic() - started)
            on_transfer(
                {
                    "received": total,
                    "size": size,
                    "resumed": offset,
                    "speed": int((total - offset) / elapsed),
                }
            )

    report()
    if offset == size:
        return
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ssl.create_default_context()), ReleaseRedirect()
    )
    headers = {"User-Agent": "Caibao-Windows", "Accept-Encoding": "identity"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
        print(f"  继续下载，已保留 {offset * 100 // size}%", flush=True)
    request = urllib.request.Request(url, headers=headers)
    with opener.open(request, timeout=25) as response:
        trusted_url(response.geturl())
        if (response.headers.get("Content-Encoding") or "identity").strip().lower() != "identity":
            raise kit.RuntimeIssue("组件响应使用了意外的内容编码，已停止。")
        content_range = response.headers.get("Content-Range")
        if response.status == 206:
            if not offset or content_range != f"bytes {offset}-{size - 1}/{size}":
                raise kit.RuntimeIssue("续传起点或文件大小不符，保留原进度，未安装。")
            pending = size - offset
        elif response.status == 200 and content_range is None:
            pending = size
        else:
            raise kit.RuntimeIssue("组件服务器返回了异常下载状态，未安装。")
        length = response.headers.get("Content-Length")
        if length is not None and length.strip() != str(pending):
            raise kit.RuntimeIssue("下载文件的大小不符，未运行。请核实下载来源。")
        if offset and response.status == 200:
            # Some servers ignore Range. Never append the entire file to a
            # prefix, or throw away the prefix if the connection breaks again.
            with destination.open("rb") as old:
                left = offset
                while left:
                    data = response.read(min(256 * 1024, left))
                    if not data:
                        raise ConnectionError()
                    if data != old.read(len(data)):
                        raise kit.RuntimeIssue("已下载的内容与来源不一致，请清理组件缓存后重试。")
                    left -= len(data)
        if partial_size(destination, package) != offset:
            raise kit.RuntimeIssue("缓存文件已发生变化，未继续写入。")
        mode = "ab" if offset else "xb"
        last_update = started
        progress = total * 10 // size
        with destination.open(mode) as out:
            info = os.fstat(out.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != offset:
                raise kit.RuntimeIssue("缓存文件已发生变化，未继续写入。")
            # read1 yields after the next available block on slow connections.
            read = getattr(response, "read1", response.read)
            while chunk := read(128 * 1024):
                if total + len(chunk) > size:
                    raise kit.RuntimeIssue("下载超出预期大小，已停止。")
                out.write(chunk)
                out.flush()
                total += len(chunk)
                report()
                now = time.monotonic()
                if total * 10 // size > progress or now - last_update >= 5:
                    progress = total * 10 // size
                    last_update = now
                    print(
                        f"  {package.name}　{total * 100 // size}%　"
                        f"{total / 1024**2:.1f} / {size / 1024**2:.1f} MiB",
                        flush=True,
                    )
                if total < size and now - started > 1800:
                    raise TimeoutError()
        if total < size:
            if offset or length is not None or total >= _BLOCK:
                raise ConnectionError()
            # A short response without size or range could be an HTML error page.
            destination.unlink()
            raise kit.RuntimeIssue("下载文件不完整，未安装。")


def acquire(package, root, cache, *, online, on_progress=None, on_transfer=None):
    """Local bundle wins. Only the pinned, fully checked file may be installed."""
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
    if kit.linked(cache):
        raise kit.RuntimeIssue("组件缓存目录不能是链接。")
    stage = partial_path(cache, package)
    if not partial_size(stage, package):
        stage.unlink(missing_ok=True)
        recover_legacy(cache, package, stage)
    for index, url in enumerate(package.urls, 1):
        print(f"正在获取 {package.name}　来源 {index}/{len(package.urls)}", flush=True)
        try:
            transfer(url, package, stage, on_progress, on_transfer=on_transfer)
        except urllib.error.HTTPError as exc:
            exc.close()
            continue
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError):
            # Preserve the already-flushed prefix across source changes and restarts.
            continue
        except kit.RuntimeIssue:
            if partial_size(stage, package) == 0:
                stage.unlink(missing_ok=True)
            raise
        try:
            verify(stage, package)
        except kit.RuntimeIssue:
            # An invalid complete response must never move into the install
            # cache or silently trigger another host. A new attempt starts clean.
            if partial_size(stage, package) == package.size:
                stage.unlink()
            raise
        os.replace(stage, saved)
        return saved
    retained = partial_size(stage, package) * 100 // package.size
    raise kit.RuntimeIssue(f"下载中断。已保留 {retained}%，请检查网络后重新准备。")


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


def prepare(edition, root, store, *, online, on_progress=None, on_transfer=None):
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
    source = original or acquire(
        edition.base, root, cache, online=online, on_progress=on_progress, on_transfer=on_transfer
    )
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
