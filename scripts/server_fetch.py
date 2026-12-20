"""Resumable public OCI download. Every byte is checked before Docker sees it."""

import concurrent.futures
import hashlib
import http.client
import io
import json
import os
import re
import tarfile
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

MIB = 1024**2
CHUNK = 4 * MIB
ORIGIN = "https://ghcr.io"
MIRROR = "https://ghcr.nju.edu.cn"
REPO = "xueyuanpang-google/napcat"
ALLOWED = {"ghcr.io", "ghcr.nju.edu.cn", "pkg-containers.githubusercontent.com"}


class Failed(Exception):
    """Messages never include a registry URL containing credentials."""


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        p = urllib.parse.urlsplit(newurl)
        if (
            p.scheme != "https"
            or p.hostname not in ALLOWED
            or p.username
            or p.password
            or p.port not in (None, 443)
        ):
            raise Failed("镜像站返回了未授权的跳转")
        # Registry authorization is supplied with add_unredirected_header.
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Registry:
    def __init__(self):
        self.lock = threading.Lock()
        self.until = 0.0
        self.token = ""
        self.opener = urllib.request.build_opener(SafeRedirect())

    def anonymous(self):
        # The public GHCR pull token is obtained from the registry, never from ~/.docker.
        with self.lock:
            if self.until < time.monotonic():
                params = urllib.parse.urlencode(
                    {"scope": "repository:" + REPO + ":pull", "service": "ghcr.io"}
                )
                with self.opener.open(ORIGIN + "/token?" + params, timeout=15) as r:
                    self.token = json.loads(r.read(65536))["token"]
                self.until = time.monotonic() + 150
            return self.token

    def request(self, host, route, **headers):
        req = urllib.request.Request(
            host + "/v2/" + REPO + "/" + route, headers={"Accept-Encoding": "identity", **headers}
        )
        if host == ORIGIN:
            req.add_unredirected_header("Authorization", "Bearer " + self.anonymous())
        return self.opener.open(req, timeout=30)

    def manifest(self, digest):
        for host in (MIRROR, ORIGIN):
            try:
                with self.request(
                    host, "manifests/" + digest, Accept="application/vnd.oci.image.manifest.v1+json"
                ) as response:
                    data = response.read(64 * 1024)
                if "sha256:" + hashlib.sha256(data).hexdigest() == digest:
                    return data
            except (OSError, ValueError, KeyError, Failed, http.client.HTTPException):
                continue
        raise Failed("无法校验镜像清单，请检查南京大学镜像站或 GHCR 连通性")


def parts(cache, descriptor):
    size = descriptor["size"]
    name = descriptor["digest"].removeprefix("sha256:")
    if (
        not re.fullmatch("[a-f0-9]{64}", name)
        or type(size) is not int
        or not 0 < size <= 1024 * MIB
    ):
        raise Failed("镜像层描述无效")
    for start in range(0, size, CHUNK):
        yield cache / f"{name}.{start:09d}", start, min(CHUNK, size - start)


def fetch_piece(registry, descriptor, piece, stop):
    path, start, length = piece
    if path.is_symlink():
        raise Failed("分段缓存不是普通文件")
    for attempt in range(5):
        if stop.is_set():
            return
        current = path.stat().st_size if path.exists() else 0
        if current == length:
            return
        if current > length:
            path.unlink()
            current = 0
        left, right = start + current, start + length - 1
        host = ORIGIN if attempt in (2, 4) else MIRROR
        try:
            with registry.request(
                host, "blobs/" + descriptor["digest"], Range=f"bytes={left}-{right}"
            ) as response:
                entire = left == 0 and right + 1 == descriptor["size"]
                expected = f"bytes {left}-{right}/{descriptor['size']}"
                if response.status == 206:
                    if response.headers.get("Content-Range") != expected:
                        raise Failed("镜像站分段范围不符")
                elif response.status != 200 or not entire:
                    raise Failed("镜像站未返回请求的分段")
                if (
                    int(response.headers.get("Content-Length", length - current))
                    != length - current
                ):
                    raise Failed("镜像站分段大小不符")
                with path.open("ab") as writer:
                    while not stop.is_set() and current < length:
                        block = response.read(min(128 * 1024, length - current))
                        if not block:
                            break
                        writer.write(block)
                        current += len(block)
                    if current == length:
                        return
        except (OSError, ValueError, KeyError, Failed, http.client.HTTPException):
            pass
        stop.wait(min(5, attempt + 1))
    raise Failed("分段下载暂时中断，已保留进度。重新运行同一条命令即可续传")


def count_bytes(items):
    return sum(
        p.stat().st_size
        for _, (p, _, n) in items
        if p.is_file() and not p.is_symlink() and p.stat().st_size <= n
    )


def transfer(registry, items, note):
    total = sum(n for _, (_, _, n) in items)
    prior = count_bytes(items)
    tick = time.monotonic()
    note(f"镜像下载 · 已有 {prior / MIB:.1f} / {total / MIB:.1f} MiB · 4 路分段")
    stop = threading.Event()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as workers:
        pending = {workers.submit(fetch_piece, registry, d, p, stop) for d, p in items}
        try:
            while pending:
                done, pending = concurrent.futures.wait(
                    pending, timeout=5, return_when=concurrent.futures.FIRST_EXCEPTION
                )
                for f in done:
                    f.result()
                now = time.monotonic()
                received = count_bytes(items)
                speed = max(0, received - prior) / max(now - tick, 0.01)
                rate = f"{speed / MIB:.2f} MiB/s" if speed >= MIB else f"{speed / 1024:.0f} KiB/s"
                note(
                    f"组件 {100 * received / total:.1f}% · {received / MIB:.1f}/{total / MIB:.1f} MiB · {rate}"
                )
                prior, tick = received, now
        finally:
            stop.set()


def assemble(cache, descriptor):
    target = cache / descriptor["digest"][7:]
    digest = hashlib.sha256()
    chunks = list(parts(cache, descriptor))
    try:
        with target.open("xb") as out:
            for file, _, size in chunks:
                data = file.read_bytes()
                if len(data) != size:
                    raise Failed("分段未完整下载")
                digest.update(data)
                out.write(data)
        if "sha256:" + digest.hexdigest() != descriptor["digest"]:
            for file, _, _ in chunks:
                file.unlink(missing_ok=True)
            raise Failed("镜像层摘要不符，拒绝导入。再次运行将仅重新下载失败层")
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return target


def verified_files(cache, raw, registry, note):
    meta = json.loads(raw)
    blobs = [meta["config"], *meta["layers"]]
    items = [(d, p) for d in blobs for p in parts(cache, d)]
    transfer(registry, items, note)
    results = []
    try:
        for desc in blobs:
            path = cache / desc["digest"][7:]
            path.unlink(missing_ok=True)
            results.append(assemble(cache, desc))
        return results
    except BaseException:
        for p in results:
            p.unlink(missing_ok=True)
        raise


def write_archive(out, raw, files, tag):
    # Docker 26 uses manifest.json. The image store in newer engines also reads OCI.
    with tarfile.open(fileobj=out, mode="w|") as tar:

        def put(name, data):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))

        def path(digest):
            return "blobs/sha256/" + digest

        manifest_hash = hashlib.sha256(raw).hexdigest()
        put(path(manifest_hash), raw)
        put("oci-layout", b'{"imageLayoutVersion":"1.0.0"}')
        put(
            "index.json",
            json.dumps(
                {
                    "schemaVersion": 2,
                    "manifests": [
                        {
                            "mediaType": "application/vnd.oci.image.manifest.v1+json",
                            "size": len(raw),
                            "digest": "sha256:" + manifest_hash,
                            "annotations": {
                                "io.containerd.image.name": "docker.io/library/" + tag,
                                "org.opencontainers.image.ref.name": tag,
                            },
                        }
                    ],
                }
            ).encode(),
        )
        put(
            "manifest.json",
            json.dumps(
                [
                    {
                        "Config": path(files[0].name),
                        "RepoTags": [tag],
                        "Layers": [path(f.name) for f in files[1:]],
                    }
                ]
            ).encode(),
        )
        for file in files:
            tar.add(file, arcname=path(file.name), recursive=False)


def load(cache, ref, config_id, tag, run, note):
    digest = ref.split("@")[1]
    cache = Path(cache) / digest[7:]
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    if cache.is_symlink() or cache.stat().st_uid != os.geteuid():
        raise Failed("下载目录权限不符")
    cache.chmod(0o700)
    registry = Registry()
    raw = registry.manifest(digest)
    meta = json.loads(raw)
    if meta["config"]["digest"] != config_id:
        raise Failed("基础镜像配置摘要不符")
    files = verified_files(cache, raw, registry, note)
    try:
        note("全部镜像层校验通过，正在导入本机 Docker")
        with tempfile.NamedTemporaryFile(dir=cache, suffix=".tar") as archive:
            write_archive(archive, raw, files, tag)
            archive.flush()
            run(
                "image",
                "load",
                "-i",
                archive.name,
                timeout=600,
                error="导入 Docker 失败，已保留分段缓存",
            )
        for desc in [meta["config"], *meta["layers"]]:
            for p, _, _ in parts(cache, desc):
                p.unlink(missing_ok=True)
    finally:
        for p in files:
            p.unlink(missing_ok=True)
