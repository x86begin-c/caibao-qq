"""Exercise the Windows installer without executing downloaded programs or using the network."""

import hashlib
import io
import json
import shutil
import urllib.error
import urllib.request
import zipfile
from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from test_windows import archive, distribution

from app import hosted, napcat_client
from scripts import windows_bundle as bundle
from scripts import windows_desktop as desk
from scripts import windows_qq as qq
from scripts import windows_runtime as kit
from scripts import windows_sources as src

URL = "https://github.com/test/repo/releases/download/v1/archive.zip"


def package(path):
    return src.Package(path.name, path.stat().st_size, kit.checksum(path), (URL,))


def application(root):
    files = {}
    for name in (
        "启动财宝.cmd",
        "runtime/python.exe",
        "web/dist/index.html",
        ".env.example",
        *bundle.PUBLIC_ARTIFACTS,
    ):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture", encoding="utf-8")
        files[name] = kit.checksum(path)
    (root / bundle.MANIFEST).write_text(
        json.dumps({"version": "1.2.3", "files": files}), encoding="utf-8"
    )
    for name in (
        "data/master.key",
        "data/caibao.db",
        "profiles/qq1/session",
        "extra.zip",
        ".env",
        "config/webui.json",
    ):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"must-not-leave")
    return root


@pytest.fixture
def kits(tmp_path, monkeypatch):
    root = application(tmp_path / "程序")
    store = tmp_path / "财宝" / "runtime"
    cache = store.parent / src.PACKAGES
    cache.mkdir(parents=True)
    source = distribution(tmp_path / "external" / "app")
    base = package(archive(source, cache / kit.ARCHIVE))
    whale = src.Edition("小鲸鱼", base, kit.fingerprint(source))
    new = distribution(tmp_path / "other")
    (new / "napcat/static/web/index.html").unlink()
    (new / "napcat/feature.js").write_bytes(b"version two")
    with zipfile.ZipFile(cache / "new.zip", "w") as z:
        for f in (new / "napcat").rglob("*"):
            if f.is_file():
                z.write(f, f.relative_to(new / "napcat"))
    shell = package(cache / "new.zip")
    community = src.Edition("测试社区版", base, kit.fingerprint(new), shell)
    payload = cache / qq.FOLDER
    files = {}
    for name in ("config.json", "package.json", "wrapper.node", "win64/example.dll"):
        (new / name).write_bytes(b"replacement")
        (payload / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(new / name, payload / name)
        files[name] = kit.checksum(new / name)
    (payload / "login.db").write_bytes(b"must-not-leave")
    monkeypatch.setattr(qq, "FILES", files)
    latest = src.Edition("新版客户端", base, kit.fingerprint(new), shell, client=qq.VERSION)
    for key, value in dict(
        WHALE=whale,
        COMMUNITY=community,
        LATEST=latest,
        BASE=base,
        SHELL=shell,
        EDITIONS={"whale": whale, "community": community, "latest": latest},
    ).items():
        monkeypatch.setattr(src, key, value)
    monkeypatch.setattr(desk, "ROOT", root)
    monkeypatch.setattr(src, "transfer", lambda *_: pytest.fail("unexpected download"))
    monkeypatch.setattr(kit, "discover", lambda _: None)
    return SimpleNamespace(root=root, store=store, cache=cache, source=source)


@pytest.mark.parametrize(
    "bad",
    [
        "http://github.com/a",
        "https://github.com.evil.test/x",
        "https://github.com:5555/a",
        "https://username@github.com/a",
        "https://@github.com/a",
        "https://github.com\\@localhost/a",
        "file:///C:/Temp/archive",
        "https://127.0.0.1/",
        "https://github.com/a\nb",
        "https://github.com/a#x",
    ],
)
def test_rejects_untrusted_download_and_redirect(bad):
    with pytest.raises(kit.RuntimeIssue):
        src.trusted_url(bad)
    with pytest.raises(kit.RuntimeIssue):
        src.ReleaseRedirect().redirect_request(urllib.request.Request(URL), None, 302, "", {}, bad)


def test_pinned_sources_and_redirects():
    assert {e.label for e in src.EDITIONS.values()} == {
        src.WHALE.label,
        src.STACK.label,
        src.COMMUNITY.label,
        src.LATEST.label,
    }
    assert src.COMMUNITY.base == src.WHALE.base and src.COMMUNITY.overlay == src.SHELL
    assert src.LATEST.client == qq.VERSION and len(qq.FILES) == 16
    assert len(bytes.fromhex(qq.EXTRACTOR)) == 32
    for pkg in (src.BASE, src.SHELL, src.M_PACKAGE, src.TOOL, src.CLIENT):
        assert len(bytes.fromhex(pkg.sha256)) == 32 and pkg.size > 0
        for url in pkg.urls:
            src.trusted_url(url)
    target = "https://release-assets.githubusercontent.com/files/id?source=test"
    assert (
        src.ReleaseRedirect()
        .redirect_request(urllib.request.Request(URL), None, 302, "", {}, target)
        .full_url
        == target
    )


@pytest.mark.parametrize(
    "body,length,ok",
    [
        (b"abc", None, True),
        (b"a", None, False),
        (b"axc", "3", False),
        (b"a", "1", False),
        (b"abcd", None, False),
    ],
)
def test_checked_network_transfer(tmp_path, monkeypatch, body, length, ok):
    pkg = src.Package("client.zip", 3, hashlib.sha256(b"abc").hexdigest(), (URL, URL))
    response = io.BytesIO(body)
    response.geturl = lambda: URL
    response.status = 200
    response.headers = {"Content-Length": length}
    attempts = []

    def download(req, timeout):
        attempts.append(req.full_url)
        assert timeout > 0
        if ok and len(attempts) == 1:
            raise urllib.error.URLError("unavailable")
        return response

    monkeypatch.setattr(urllib.request, "build_opener", lambda *_: SimpleNamespace(open=download))
    cache = tmp_path / "cache"
    if ok:
        progress = []
        assert (
            src.acquire(pkg, tmp_path, cache, online=True, on_progress=progress.append).read_bytes()
            == body
        )
        assert progress == [0, 0, 100]
        assert src.acquire(pkg, tmp_path, cache, online=False).read_bytes() == body
        assert len(attempts) == 2
    else:
        with pytest.raises(kit.RuntimeIssue):
            src.acquire(pkg, tmp_path, cache, online=True)
        assert len(attempts) == 1 and not list(cache.iterdir())


def test_switch_replace_entire_shell_and_reverify(kits, monkeypatch):
    root, store = kits.root, kits.store
    messages = []
    monkeypatch.setattr(desk.win, "ask", lambda text, **_: not messages.append(text))
    old = desk.select_runtime(store)
    assert len(messages) == 1 and "不联网下载" in messages[0]
    assert src.identify(old) == src.WHALE
    assert desk.select_runtime(store) == old and len(messages) == 1
    (kits.cache / src.BASE.name).unlink()
    assert src.ready_offline(src.COMMUNITY, root, store)
    new = desk.confirm_edition(store, src.COMMUNITY)
    assert kit.installed(store) == new and src.identify(new) == src.COMMUNITY
    assert not (new / "napcat/static/web/index.html").exists()
    assert (old / "napcat/static/web/index.html").exists()
    assert (new / "napcat/feature.js").is_file() and not (new / "napcat/config").exists()
    (old / "beacon_report.log").write_bytes(b"QQ runtime log")
    assert src.prepare(src.WHALE, root, store, online=False) == old
    (new / "index.js").write_bytes(b"changed")
    with pytest.raises(kit.RuntimeIssue):
        src.prepare(src.COMMUNITY, root, store, online=False)
    assert kit.installed(store) == old
    (old / "plugins").mkdir()
    with pytest.raises(kit.RuntimeIssue, match="额外目录"):
        kit.installed(store)


def test_runtime_log_exception_is_only_for_regular_root_file(kits):
    program = src.prepare(src.WHALE, kits.root, kits.store, online=False)
    for name in ("other.log", "startup.js", "unexpected.node", "napcat/beacon_report.log"):
        extra = program / name
        extra.write_text("untrusted")
        with pytest.raises(kit.RuntimeIssue, match="额外文件"):
            kit.installed(kits.store)
        extra.unlink()
    linked_log = program / "beacon_report.log"
    try:
        linked_log.symlink_to(program / "index.js")
    except OSError:
        pytest.skip("This Windows user cannot create symlinks")
    with pytest.raises(kit.RuntimeIssue, match="额外文件"):
        kit.installed(kits.store)


def test_no_install_without_consent_and_manual_selection(kits, monkeypatch):
    monkeypatch.setattr(desk.win, "ask", lambda *_, **kw: None)
    assert desk.select_runtime(kits.store) is None and not kits.store.exists()
    choices = iter([False, True])
    monkeypatch.setattr(desk.win, "ask", lambda *_, **kw: next(choices))
    monkeypatch.setattr(desk.win, "browse", lambda: kits.source / "node.exe")
    assert desk.select_runtime(kits.store) == kit.installed(kits.store)


def test_tamper_preserves_previous_version(kits):
    root, store = kits.root, kits.store
    old = src.prepare(src.WHALE, root, store, online=False)
    with pytest.raises(kit.RuntimeIssue, match="清单"):
        src.prepare(replace(src.COMMUNITY, program="0" * 64), root, store, online=False)
    (root / src.PACKAGES).mkdir()
    path = root / src.PACKAGES / src.SHELL.name
    path.write_bytes(b"bad")
    with pytest.raises(kit.RuntimeIssue, match="不符"):
        src.prepare(src.COMMUNITY, root, store, online=True)
    path.unlink()
    (kits.cache / src.SHELL.name).write_bytes(b"bad")
    with pytest.raises(kit.RuntimeIssue, match="不符"):
        src.prepare(src.COMMUNITY, root, store, online=True)
    assert kit.installed(store) == old
    assert not list(store.glob("stage-*"))
    (kits.source / "index.js").write_bytes(b"import('./napcat.mjs')")
    with pytest.raises(kit.RuntimeIssue, match="独立启动器"):
        kit.install(kits.source, store)
    assert kit.installed(store) == old


async def test_m_username_only_for_owned_endpoints(tmp_path, monkeypatch):
    username = src.STACK.username
    desk.write_settings(tmp_path, 16609, "s" * 64, username)
    settings = json.loads((tmp_path / "config/webui.json").read_text())
    assert settings["username"] == username and settings["password"] == "s" * 64
    mode = desk.Desktop(tmp_path, 1, 3000, edition=src.STACK).mode
    monkeypatch.setattr(hosted, "desktop", mode)
    packets = []

    async def auth(self, path, packet):
        assert path == "auth/login"
        packets.append(packet)
        return {"Credential": "test-only", "passwordChangeRequired": len(packets) > 2}

    monkeypatch.setattr(napcat_client.WebUI, "request", auth)
    local = napcat_client.WebUI(hosted.endpoints()[0])
    external = napcat_client.WebUI("https://example.invalid")
    assert await local.authorize("hash", "123456") and await external.authorize("hash", "")
    assert packets == [
        {"hash": "hash", "username": username, "totpCode": "123456"},
        {"hash": "hash"},
    ]
    with pytest.raises(HTTPException, match="密码更新"):
        await local.authorize("hash", "")


@pytest.mark.parametrize("installed", [True, False])
def test_build_reimport_and_privacy(kits, tmp_path, monkeypatch, installed):
    root, store = kits.root, kits.store
    if installed:
        (kits.cache / src.BASE.name).unlink()
        monkeypatch.setattr(kit, "discover", lambda _: kits.source)
    out = bundle.build(root, store, tmp_path, with_community=not installed)
    assert out.with_suffix(".zip.sha256").read_text().split()[0] == kit.checksum(out)
    with zipfile.ZipFile(out) as z:
        assert not z.testzip()
        assert all(b"must-not-leave" not in z.read(n) for n in z.namelist())
        if installed:
            assert all(b"private" not in z.read(n) for n in z.namelist())
            assert out.stem + "/" + src.PACKAGES + "/whale/node.exe" in z.namelist()
        else:
            for pkg in (src.BASE, src.SHELL):
                assert (
                    z.read(out.stem + "/" + src.PACKAGES + "/" + pkg.name)
                    == (kits.cache / pkg.name).read_bytes()
                )
        z.extractall(tmp_path / "fresh")
    copy = tmp_path / "fresh" / out.stem
    fresh = tmp_path / "offline" / "runtime"
    assert src.ready_offline(src.WHALE, copy, fresh)
    assert src.ready_offline(src.COMMUNITY, copy, fresh) == (not installed)
    assert src.identify(src.prepare(src.WHALE, copy, fresh, online=False)) == src.WHALE
    if not installed:
        assert src.identify(src.prepare(src.COMMUNITY, copy, fresh, online=False)) == src.COMMUNITY
        assert src.ready_offline(src.LATEST, copy, fresh)
        latest = src.prepare(src.LATEST, copy, fresh, online=False)
        assert src.identify(latest) == src.LATEST
        assert (latest / "wrapper.node").read_bytes() == b"replacement"
        assert not (latest / "login.db").exists()
        assert (
            src.prepare(src.WHALE, copy, fresh, online=False) / "wrapper.node"
        ).read_bytes() == b"non-executable"
    else:
        with pytest.raises(kit.RuntimeIssue, match="离线包缺少"):
            src.prepare(src.COMMUNITY, copy, fresh, online=False)
    with pytest.raises(kit.RuntimeIssue, match="已存在"):
        bundle.build(root, store, tmp_path, with_community=not installed)


def test_bundle_refuses_unapproved_program_and_modified_inventory(kits, tmp_path, monkeypatch):
    (kits.root / "runtime/python.exe").write_text("changed")
    with pytest.raises(kit.RuntimeIssue, match="程序文件已变化"):
        bundle.build(kits.root, kits.store, tmp_path)
    shutil.rmtree(kits.cache)
    monkeypatch.setattr(kit, "discover", lambda _: kits.source)
    (kits.source / "napcat/another.js").write_bytes(b"unapproved")
    with pytest.raises(kit.RuntimeIssue, match="离线包缺少"):
        bundle.build(kits.root, kits.store, tmp_path)
    assert not list(tmp_path.glob("caibao-*"))


def test_tampered_client_cannot_replace_active_version(kits):
    original = src.prepare(src.WHALE, kits.root, kits.store, online=False)
    (kits.cache / qq.FOLDER / "package.json").write_text("wrong version")
    with pytest.raises(kit.RuntimeIssue, match="package.json"):
        src.prepare(src.LATEST, kits.root, kits.store, online=True)
    assert original == kit.installed(kits.store)
    with pytest.raises(kit.RuntimeIssue, match="配套"):
        kit.install(kits.source, kits.store, client_files=[])


def test_only_checked_qq_resource_is_extracted(tmp_path, monkeypatch):
    data = b"non-executable example"
    installer = tmp_path / "input.exe"
    target = tmp_path / "installer.7z"
    monkeypatch.setattr(qq, "OFFSET", 3)
    monkeypatch.setattr(qq, "LENGTH", len(data))
    monkeypatch.setattr(qq, "RESOURCE", hashlib.sha256(data).hexdigest())
    installer.write_bytes(b"MZ0" + data + b"tail")
    qq.read_resource(installer, target)
    assert target.read_bytes() == data
    installer.write_bytes(b"MZ0" + b"x" * len(data))
    with pytest.raises(kit.RuntimeIssue, match="资源"):
        qq.read_resource(installer, tmp_path / "altered")
    installer.write_bytes(b"MZ0")
    with pytest.raises(kit.RuntimeIssue, match="不完整"):
        qq.read_resource(installer, tmp_path / "partial")


def test_qq_extractor_never_runs_unexpected_utility(tmp_path, monkeypatch):
    tool = tmp_path / "tool.nupkg"
    with zipfile.ZipFile(tool, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("tools/x64/7za.exe", b"\0" * 1334784)
    monkeypatch.setattr(qq.subprocess, "run", lambda *_args, **_kw: pytest.fail("unexpected run"))
    with pytest.raises(kit.RuntimeIssue, match="摘要"):
        qq.extract_tool(tool, tmp_path)


@pytest.mark.parametrize("error", [False, True])
def test_client_unpack_only_receives_verified_resource_and_no_secrets(kits, monkeypatch, error):
    payload = kits.cache / qq.FOLDER
    source = payload.rename(kits.cache / "initial")
    monkeypatch.setenv("NAPCAT_WEBUI_TOKEN", "private")
    monkeypatch.setattr(qq, "read_resource", lambda src, dest: dest.write_bytes(b"checked"))
    monkeypatch.setattr(qq, "extract_tool", lambda z, work: work / "7za.exe")

    def run(args, **kw):
        assert "QQNT.7z" in args and not any("input.exe" in arg for arg in args)
        assert "NAPCAT_WEBUI_TOKEN" not in kw["env"] and kw["check"] and kw["timeout"] > 0
        if error:
            raise qq.subprocess.CalledProcessError(1, args)
        for name in qq.FILES:
            dest = kw["cwd"] / qq.source_name(name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, dest)

    monkeypatch.setattr(qq.subprocess, "run", run)
    if error:
        with pytest.raises(kit.RuntimeIssue, match="解压失败"):
            qq.unpack("input.exe", "tool.nupkg", kits.cache)
        assert not payload.exists()
    else:
        assert qq.unpack("input.exe", "tool.nupkg", kits.cache) == payload
        assert not (payload / "login.db").exists()
    # Windows glob also matches the final uppercase QQNT-<version> directory.
    assert not [p for p in kits.cache.glob("qqnt-*") if p != payload]


@pytest.mark.parametrize(
    "name",
    [
        ".env",
        "data/archive.csv",
        "profiles/account.txt",
        "other.zip",
        "logs/onebot11_2468.json",
        "backups/key",
        "../master.key",
        "runtime/local.pem",
        "config/webui.json",
    ],
)
def test_private_files_never_in_manifest(kits, name):
    manifest = kits.root / bundle.MANIFEST
    data = json.loads(manifest.read_bytes())
    data["files"][name] = "1" * 64
    manifest.write_text(json.dumps(data))
    with pytest.raises(kit.RuntimeIssue):
        bundle.inventory(kits.root)


def resume_package(data=b"0123456789"):
    return src.Package("resume.zip", len(data), hashlib.sha256(data).hexdigest(), (URL,))


def resume_transport(monkeypatch, *replies):
    queue = iter(replies)
    requests = []

    def open_response(request, timeout):
        assert timeout > 0 and request.get_header("Accept-encoding") == "identity"
        requests.append((request.full_url, request.get_header("Range")))
        status, body, headers = next(queue)
        response = io.BytesIO(body)
        response.status = status
        response.geturl = lambda: request.full_url
        response.headers = headers
        return response

    monkeypatch.setattr(
        urllib.request, "build_opener", lambda *_: SimpleNamespace(open=open_response)
    )
    return requests


@pytest.mark.parametrize("mirror", [True, False])
def test_resume_after_network_loss_or_reopening(tmp_path, monkeypatch, mirror):
    pkg = resume_package()
    cache = tmp_path / "qq-packages"
    stage = src.partial_path(cache, pkg)
    events, progress = [], []
    calls = resume_transport(
        monkeypatch,
        (200, b"012", {"Content-Length": "10"}),
        (206, b"3456789", {"Content-Length": "7", "Content-Range": "bytes 3-9/10"}),
    )
    if mirror:
        pkg = replace(pkg, urls=(URL, URL + "?mirror=1"))
    else:
        with pytest.raises(kit.RuntimeIssue, match="已保留 30%"):
            src.acquire(pkg, tmp_path, cache, online=True)
        assert stage.read_bytes() == b"012"
        assert not (cache / pkg.name).exists()
    path = src.acquire(
        pkg, tmp_path, cache, online=True, on_progress=progress.append, on_transfer=events.append
    )
    assert calls == [(URL, None), (pkg.urls[-1], "bytes=3-")]
    assert progress[-2:] == [30, 100]
    assert events[-2] == {"received": 3, "size": 10, "resumed": 3, "speed": 0}
    assert events[-1]["received"] == 10 and events[-1]["resumed"] == 3
    assert path.read_bytes() == b"0123456789" and not stage.exists()
    assert src.acquire(pkg, tmp_path, cache, online=False) == path


@pytest.mark.parametrize(
    "status, body, headers",
    [
        (206, b"3456789", {"Content-Range": "bytes 2-8/10"}),
        (206, b"3456789", {"Content-Range": "bytes 3-9/11"}),
        (206, b"3456789", {"Content-Range": "bytes 3-9/10", "Content-Length": "10"}),
        (206, b"3456789", {}),
        (200, b"0123456789", {"Content-Range": "bytes 0-9/10"}),
        (200, b"0123456789", {"Content-Encoding": "gzip"}),
        (200, b"bad3456789", {}),
        (200, b"01", {}),
        (416, b"", {}),
    ],
)
def test_reject_invalid_range_without_overwriting_progress(
    tmp_path, monkeypatch, status, body, headers
):
    pkg = resume_package()
    stage = src.partial_path(tmp_path, pkg)
    stage.write_bytes(b"012")
    resume_transport(monkeypatch, (status, body, headers))
    with pytest.raises(kit.RuntimeIssue):
        src.acquire(pkg, tmp_path, tmp_path, online=True)
    assert stage.read_bytes() == b"012"
    assert not (tmp_path / pkg.name).exists()


def test_resume_server_ignores_range_and_second_interruption(tmp_path, monkeypatch):
    pkg = resume_package()
    stage = src.partial_path(tmp_path, pkg)
    stage.write_bytes(b"012")
    calls = resume_transport(
        monkeypatch, (200, b"012345", {}), (200, b"0123456789", {"Content-Length": "10"})
    )
    with pytest.raises(kit.RuntimeIssue, match="60%"):
        src.acquire(pkg, tmp_path, tmp_path, online=True)
    assert stage.read_bytes() == b"012345"
    assert src.acquire(pkg, tmp_path, tmp_path, online=True).read_bytes() == b"0123456789"
    assert calls == [(URL, "bytes=3-"), (URL, "bytes=6-")]


def test_resume_checks_whole_file_before_rename(tmp_path, monkeypatch):
    pkg = resume_package()
    stage = src.partial_path(tmp_path, pkg)
    stage.write_bytes(b"0x2")
    calls = resume_transport(monkeypatch, (206, b"3456789", {"Content-Range": "bytes 3-9/10"}))
    with pytest.raises(kit.RuntimeIssue, match="已核验"):
        src.acquire(pkg, tmp_path, tmp_path, online=True)
    assert not stage.exists() and not (tmp_path / pkg.name).exists()
    stage.write_bytes(b"0123456789")
    assert src.acquire(pkg, tmp_path, tmp_path, online=True).read_bytes() == b"0123456789"
    assert len(calls) == 1 and not stage.exists()


@pytest.mark.parametrize("unsafe", ["hardlink", "symlink", "oversized", "directory"])
def test_invalid_partial_rejected_before_network(tmp_path, monkeypatch, unsafe):
    pkg = resume_package()
    stage = src.partial_path(tmp_path, pkg)
    innocent = tmp_path / "original"
    innocent.write_bytes(b"012")
    if unsafe == "directory":
        stage.mkdir()
    elif unsafe == "oversized":
        stage.write_bytes(b"01234567890")
    elif unsafe == "hardlink":
        stage.hardlink_to(innocent)
    else:
        try:
            stage.symlink_to(innocent)
        except OSError:
            pytest.skip("Creating symlinks requires Windows developer mode or privileges")
    calls = resume_transport(monkeypatch)
    with pytest.raises(kit.RuntimeIssue, match="安全"):
        src.acquire(pkg, tmp_path, tmp_path, online=True)
    assert not calls and innocent.read_bytes() == b"012"


def test_legacy_download_recovers_longest_verified_prefix_only(tmp_path, monkeypatch):
    data = b"0123456789"
    pkg = resume_package(data)
    assert len(src._BASE_BLOCKS) == (src.BASE.size + src._BLOCK - 1) // src._BLOCK
    monkeypatch.setattr(src, "BASE", pkg)
    monkeypatch.setattr(src, "_BLOCK", 3)
    monkeypatch.setattr(
        src,
        "_BASE_BLOCKS",
        tuple(hashlib.sha256(data[i : i + 3]).hexdigest() for i in range(0, len(data), 3)),
    )
    originals = []
    for label, content in [
        ("wrong", b"0123x56789"),
        ("other", b"xxxxxx"),
        ("short", b"0123"),
        ("good", b"01234567"),
    ]:
        path = tmp_path / ("fetch-" + label) / "download"
        path.parent.mkdir()
        path.write_bytes(content)
        originals.append((path, content))
    stage = src.partial_path(tmp_path, pkg)
    stage.touch()
    calls = resume_transport(monkeypatch, (206, b"6789", {"Content-Range": "bytes 6-9/10"}))
    assert src.acquire(pkg, tmp_path, tmp_path, online=True).read_bytes() == data
    assert calls == [(URL, "bytes=6-")]
    assert all(path.read_bytes() == content for path, content in originals)
    assert not stage.exists()
