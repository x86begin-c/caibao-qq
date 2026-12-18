"""Ensure extracted native builds do not depend on file timestamps or Node.js."""

import os

from scripts import start


def test_prebuilt_assets_survive_extraction_and_detect_changes(tmp_path, monkeypatch):
    web = tmp_path / "解压 后台" / "web"
    dist = web / "dist"
    for name in ("dist", "public/icons", "src/components"):
        (web / name).mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(start, "WEB", web)
    monkeypatch.setattr(start, "BUILD", dist / "index.html")
    monkeypatch.setattr(start, "BUNDLE", dist / ".bundle-sha256")
    assert start.needs_build()
    for src in start.web_sources():
        src.write_text("source", "utf-8")
    component = web / "src/components/Example.vue"
    component.write_text("前端", "utf-8")
    icon = web / "public/icons/icon.png"
    icon.write_bytes(b"demo")
    start.BUILD.write_text("release", "utf-8")
    start.BUNDLE.write_text(start.web_fingerprint(), "ascii")
    os.utime(start.BUILD, (100, 100))
    assert not start.needs_build()
    component.write_text("改动", "utf-8")
    assert start.needs_build()
    component.write_text("前端", "utf-8")
    assert not start.needs_build()
    icon.unlink()
    assert start.needs_build()
    icon.write_bytes(b"demo")
    start.BUILD.write_text("broken", "utf-8")
    assert start.needs_build()
