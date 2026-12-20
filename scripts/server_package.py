"""Build a self-contained, deterministic upgrade tool without user files or client binaries."""

import hashlib
import json
import zipfile
from pathlib import Path

if __package__:
    from .server_qq import VERSION
else:
    from server_qq import VERSION

ROOT = Path(__file__).resolve().parents[1]


def package(root=ROOT):
    standard = root / f"caibao-{VERSION}.zip"
    name = root / f"caibao-{VERSION}-linux-x64.pyz"
    prefix = standard.stem + "/"
    contents = {
        "scripts/server_qq.py": "__main__.py",
        "scripts/server_fetch.py": "server_fetch.py",
        "LICENSE": "LICENSE",
        "docs/THIRD-PARTY-NOTICES.txt": "NOTICE.txt",
        "scripts/linux-qq/Dockerfile": "scripts/linux-qq/Dockerfile",
        "scripts/linux-qq/start.sh": "scripts/linux-qq/start.sh",
        "scripts/linux-qq/launcher.cjs": "scripts/linux-qq/launcher.cjs",
        "scripts/linux-qq/friends.cjs": "scripts/linux-qq/friends.cjs",
        "scripts/windows-groups.mjs": "scripts/linux-qq/windows-groups.mjs",
        "scripts/napcat-groups.mjs": "scripts/linux-qq/napcat-groups.mjs",
        "bridge/worker.cjs": "bridge/worker.cjs",
        "bridge/protocol.cjs": "bridge/protocol.cjs",
        "bridge/windows-login.cjs": "bridge/windows-login.cjs",
        "bridge/package.json": "bridge/package.json",
        "bridge/package-lock.json": "bridge/package-lock.json",
    }
    with zipfile.ZipFile(standard) as source:
        for file in source.namelist():
            rel = file.removeprefix(prefix)
            if rel.startswith("web/dist/") or (rel.startswith("app/") and rel.endswith(".py")):
                contents[rel] = rel
        if "web/dist/index.html" not in contents or "app/main.py" not in contents:
            raise ValueError("First build the standard release, including the web application")
        if json.loads(source.read(prefix + "bridge/package.json"))["version"] != VERSION:
            raise ValueError("Mismatched versions")
        with zipfile.ZipFile(name, "w") as dest:
            for rel, path in sorted(contents.items()):
                data = source.read(prefix + rel)
                if (root / rel).read_bytes() != data:
                    raise ValueError(f"Stale release input: {rel}")
                entry = zipfile.ZipInfo(path, date_time=(2020, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                dest.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    digest = hashlib.sha256(name.read_bytes()).hexdigest()
    name.with_suffix(".pyz.sha256").write_text(
        f"{digest}  {name.name}\n", encoding="ascii", newline="\n"
    )
    print(name.name, len(contents), "files", name.stat().st_size, "bytes", digest)
    return name


if __name__ == "__main__":
    package()
