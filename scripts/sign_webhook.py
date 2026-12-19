"""Generate signed bytes for the website adapter. Prints headers only unless --send is supplied."""

import argparse
import getpass
import hashlib
import hmac
import json
import os
import time
from pathlib import Path
from urllib.parse import urlsplit


def signed_body(data, key, timestamp=None):
    stamp = str(int(time.time()) if timestamp is None else timestamp)
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode(
        "utf-8"
    )
    signature = hmac.new(
        key.encode("utf-8"), stamp.encode("ascii") + b"." + body, hashlib.sha256
    ).hexdigest()
    return body, {
        "Content-Type": "application/json",
        "X-Timestamp": stamp,
        "X-Signature": signature,
    }


def main():
    parser = argparse.ArgumentParser(
        description="为网站事件生成签名。仅在明确提供 --send 时提交真实请求。"
    )
    parser.add_argument("json_file", type=Path, help="UTF-8 的事件文件，需提供 id 和 event")
    parser.add_argument("--send", metavar="URL", help="网站接口页面显示的回调地址")
    args = parser.parse_args()
    data = json.loads(args.json_file.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not data.get("id") or not data.get("event"):
        parser.error("请填写唯一事件 id 和 event")
    key = (
        os.getenv("CAIBAO_HOOK_SECRET")
        or os.getenv("YQ_HOOK_SECRET")
        or getpass.getpass("签名密钥（不会显示） ")
    )
    if len(key) < 24:
        parser.error("签名密钥至少 24 个字符")
    body, headers = signed_body(data, key)
    if len(body) >= 65536:
        parser.error("回调正文必须小于 65536 字节")
    if not args.send:
        print(json.dumps(headers, ensure_ascii=False))
        print(body.decode("utf-8"))
        return
    import httpx

    url = urlsplit(args.send)
    local = url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1", "::1")
    if (
        (url.scheme != "https" and not local)
        or not url.path.startswith("/api/hooks/")
        or url.username
    ):
        parser.error("仅接受 HTTPS 或本机回环的回调地址")
    with httpx.Client(trust_env=False, follow_redirects=False, timeout=12) as c:
        r = c.post(args.send, content=body, headers=headers)
    print(r.status_code, r.text[:512])
    if not r.is_success:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
