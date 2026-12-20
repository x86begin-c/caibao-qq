"""Exercise the Linux image transfer against deterministic, local registry responses."""

import hashlib
import io
import json
import sys
import tarfile
import threading
from urllib.request import Request

import pytest

from scripts import server_fetch as fetch
from scripts import server_qq as setup

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux docker tooling")


def descriptor(data):
    return {"digest": "sha256:" + hashlib.sha256(data).hexdigest(), "size": len(data)}


class Reply(io.BytesIO):
    status = 206


class Fixture:
    def __init__(self, *pieces):
        self.blobs = {descriptor(p)["digest"]: p for p in pieces}
        self.sizes = []
        self.ranges = []

    def request(self, host, route, **options):
        assert host == fetch.MIRROR
        data = self.blobs[route.removeprefix("blobs/")]
        start, end = map(int, options["Range"].removeprefix("bytes=").split("-"))
        part = data[start : end + 1]
        self.ranges.append((start, end))
        self.sizes.append(len(part))
        resp = Reply(part)
        resp.headers = {
            "Content-Range": f"bytes {start}-{end}/{len(data)}",
            "Content-Length": str(len(part)),
        }
        return resp


def test_verified_parallel_resume_and_docker_layout(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "CHUNK", 5)
    config = b'{"architecture":"amd64"}'
    data = b"sample image layer"
    reg = Fixture(config, data)
    raw = json.dumps({"config": descriptor(config), "layers": [descriptor(data)]}).encode()
    (part, _, _), *_ = fetch.parts(tmp_path, descriptor(data))
    part.write_bytes(data[:3])
    results = fetch.verified_files(tmp_path, raw, reg, lambda text: None)
    assert [f.read_bytes() for f in results] == [config, data]
    assert (3, 4) in reg.ranges
    assert sum(reg.sizes) == len(config) + len(data) - 3
    reg.sizes.clear()
    results = fetch.verified_files(tmp_path, raw, reg, lambda text: None)
    assert not reg.sizes
    buf = io.BytesIO()
    fetch.write_archive(buf, raw, results, "caibao:check")
    buf.seek(0)
    with tarfile.open(fileobj=buf) as tar:
        obj = json.load(tar.extractfile("manifest.json"))[0]
        assert obj["RepoTags"] == ["caibao:check"]
        assert tar.extractfile(obj["Config"]).read() == config
        assert tar.extractfile(obj["Layers"][0]).read() == data
        assert (
            json.load(tar.extractfile("index.json"))["manifests"][0]["digest"]
            == descriptor(raw)["digest"]
        )


def test_bad_layer_not_passed_to_docker(tmp_path):
    reg = Fixture(b"good", b"archive")
    meta = descriptor(b"good")
    reg.blobs[meta["digest"]] = b"evil"
    raw = json.dumps({"config": meta, "layers": [descriptor(b"archive")]}).encode()
    with pytest.raises(fetch.Failed, match="摘要"):
        fetch.verified_files(tmp_path, raw, reg, lambda text: None)
    assert not (tmp_path / meta["digest"][7:]).exists()
    assert all(not p.exists() for p, _, _ in fetch.parts(tmp_path, meta))
    assert all(p.exists() for p, _, _ in fetch.parts(tmp_path, descriptor(b"archive")))


def test_untrusted_redirect_rejected_and_auth_not_forwarded():
    request = Request(fetch.ORIGIN + "/public")
    request.add_unredirected_header("Authorization", "Bearer local-test")
    handler = fetch.SafeRedirect()
    for url in ("https://example.org/blob", "http://ghcr.io/public", "https://user@ghcr.io/x"):
        with pytest.raises(fetch.Failed):
            handler.redirect_request(request, None, 302, "", {}, url)
    redirected = handler.redirect_request(
        request, None, 302, "", {}, "https://pkg-containers.githubusercontent.com/blob"
    )
    assert not redirected.has_header("Authorization")


def test_wrong_range_cannot_be_appended(tmp_path, monkeypatch):
    meta = descriptor(b"right file")
    part = next(fetch.parts(tmp_path, meta))
    part[0].write_bytes(b"rig")
    reg = Fixture(b"right file")

    def wrong(*a, **kw):
        r = Reply(b"abcdefg")
        r.headers = {"Content-Range": "bytes 0-6/10"}
        return r

    reg.request = wrong
    stop = threading.Event()
    monkeypatch.setattr(stop, "wait", lambda t: None)
    with pytest.raises(fetch.Failed):
        fetch.fetch_piece(reg, meta, part, stop)
    assert part[0].read_bytes() == b"rig"


def test_match_local_mirror_by_image_id_no_registry_or_pull(monkeypatch):
    commands = []
    mirror = setup.UPSTREAM.replace("ghcr.io/", "ghcr.nju.edu.cn/")
    item = {"Id": setup.UPSTREAM_ID, "Architecture": "amd64", "Os": "linux"}
    monkeypatch.setattr(
        setup, "inspect", lambda kind, name, optional: item if name == mirror else None
    )
    monkeypatch.setattr(fetch, "load", lambda *a, **k: pytest.fail("no new downloads"))
    monkeypatch.setattr(setup, "run", lambda *a, **k: commands.append(a))
    result = setup.upstream()
    assert commands == [("tag", setup.UPSTREAM_ID, result)]
    item["Id"] = "bad image"
    with pytest.raises(setup.Stop, match="镜像摘要"):
        setup.upstream()
