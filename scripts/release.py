"""Build a source + browser release from an explicit allowlist, without local databases or secrets."""

import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path

if __package__:
    from .start import BUNDLE, web_fingerprint
else:
    from start import BUNDLE, web_fingerprint

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
VERSION = json.loads((WEB / "package.json").read_text("utf-8"))["version"]
NAME = f"caibao-{VERSION}"
FILES = (
    "README.md",
    "LICENSE",
    "CONTRIBUTING.md",
    "SECURITY.md",
    ".gitattributes",
    ".dockerignore",
    ".gitignore",
    ".env.example",
    ".prettierrc.json",
    "Dockerfile",
    "compose.yaml",
    "compose.qq.yaml",
    "compose.postgres.yaml",
    "start.cmd",
    "start-qq.cmd",
    "start-windows.cmd",
    "start-wechat.cmd",
    "scripts/wechat-windows.lock.json",
    "start.sh",
    "scripts/qq-entrypoint.sh",
    "scripts/linux-qq/Dockerfile",
    "scripts/linux-qq/start.sh",
    "scripts/linux-qq/launcher.cjs",
    "scripts/linux-qq/friends.cjs",
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "requirements-windows.txt",
    "requirements-postgres.txt",
    "bridge/package.json",
    "bridge/package-lock.json",
    "web/package.json",
    "web/package-lock.json",
    "web/index.html",
    "web/tsconfig.json",
    "web/vite.config.ts",
)
PATTERNS = (
    "app/*.py",
    "tests/*.py",
    "tests/*.cjs",
    "bridge/*.cjs",
    "bridge/test/*.cjs",
    "scripts/*.py",
    "scripts/*.mjs",
    "examples/*.json",
    "docs/*.md",
    "docs/*.txt",
    "docs/images/*.png",
    "web/src/**/*.ts",
    "web/src/**/*.vue",
    "web/src/**/*.css",
    "web/public/*.svg",
    "web/public/icons/*.png",
    "web/public/manifest.webmanifest",
    "web/public/sw.js",
    "web/dist/manifest.webmanifest",
    "web/dist/sw.js",
    "web/dist/icons/*.png",
    "web/dist/*.html",
    "web/dist/*.svg",
    "web/dist/assets/*.js",
    "web/dist/assets/*.css",
    "web/dist/assets/*.woff2",
)


def notices():
    lock = json.loads((WEB / "package-lock.json").read_text("utf-8"))
    items = [
        "Caibao Console " + VERSION + " · frontend third-party notices",
        "From web/package-lock.json, including production dependencies that may be tree-shaken.",
        "Each entry retains its original license. Python and build-time tools are installed separately.",
    ]
    for path, entry in sorted(lock["packages"].items()):
        if not path or entry.get("dev"):
            continue
        directory = WEB / path
        meta = json.loads((directory / "package.json").read_text("utf-8"))
        if meta["version"] != entry["version"]:
            raise RuntimeError("Reinstall pinned npm dependencies before packaging: " + path)
        items.append("\n" + "=" * 70)
        items.append(f"{meta['name']} {meta['version']} ({meta['license']})")
        files = sorted(
            p
            for p in directory.iterdir()
            if p.is_file() and re.match("^(licen[cs]e|notice|copying)", p.name, re.I)
        )
        if not files:
            if meta["license"] != "MIT":
                raise RuntimeError("Missing notice: " + path)
            author = meta["author"]
            if isinstance(author, dict):
                author = author["name"]
            items.append("Author as recorded in package.json: " + author)
            items.append("The npm package declares MIT and includes no separate LICENSE file.")
            standard = (WEB / "node_modules/vue/LICENSE").read_text("utf-8")
            items.append(
                "MIT License\n\n" + standard[standard.index("Permission is hereby granted") :]
            )
        for file in files:
            items.append(file.read_text("utf-8").strip())
    (ROOT / "docs/THIRD-PARTY-NOTICES.txt").write_text(
        "\n".join(line.rstrip() for line in "\n".join(items).splitlines()) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def build():
    if not (WEB / "dist/index.html").is_file():
        raise RuntimeError("Build web/dist first")
    notices()
    items = {ROOT / x for x in FILES}
    for pattern in PATTERNS:
        items.update(ROOT.glob(pattern))
    sources = [p for p in items if WEB in p.parents and WEB / "dist" not in p.parents]
    if max(p.stat().st_mtime for p in sources) > (WEB / "dist/index.html").stat().st_mtime + 1:
        raise RuntimeError("Rebuild browser assets before packaging")
    BUNDLE.write_text(web_fingerprint(), encoding="ascii")
    items.add(BUNDLE)
    output = ROOT / (NAME + ".zip")
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for file in sorted(items, key=lambda f: (WEB / "dist" in f.parents, f.as_posix())):
            rel = file.relative_to(ROOT)
            if not file.is_file() or file.resolve() != file or rel.parts[0] in {"data", "scratch"}:
                raise RuntimeError(f"Unexpected input {rel}")
            entry = zipfile.ZipInfo.from_file(file, NAME + "/" + rel.as_posix())
            entry.create_system = 3
            mode = 0o755 if file.name == "start.sh" else 0o644
            entry.external_attr = (stat.S_IFREG | mode) << 16
            archive.writestr(
                entry, file.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
            )
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() or len(archive.namelist()) != len(items):
            raise RuntimeError("ZIP verification failed")
    sha = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix(".zip.sha256").write_text(
        sha + "  " + output.name + "\n", encoding="ascii", newline="\n"
    )
    print(output.name, len(items), "files", output.stat().st_size, "bytes", sha)


if __name__ == "__main__":
    build()
