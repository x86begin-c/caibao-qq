"""No live QQ. Exercise both directions of the real Windows group control pipe."""

import asyncio
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.windows_groups import GroupPipe

ROOT = Path(__file__).resolve().parents[1]
QQ = "12345678"
GROUP = "22334456"


async def exercise_pipe(node, log):
    proc = subprocess.Popen(
        [node, str(ROOT / "tests/napcat-group-peer.cjs"), "--native", str(log)],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    pipe = GroupPipe(proc)
    try:
        called = []

        async def verify():
            called.append(qq)
            return qq

        qq = QQ
        target = dict(qq=QQ, group=GROUP)
        checked = await pipe.request("inspect", target, verify, 8)
        assert checked["state"] == "ready" and checked["option"] == 5
        assert checked["question"] == "最近在读哪一本书？"
        assert not log.exists() and len(called) == 1
        packet = dict(
            target,
            operation="b" * 32,
            confirmed=True,
            verification="小王子",
            option=5,
            question=checked["question"],
            name=checked["name"],
        )

        identities = iter([QQ, "22331100"])

        async def changed():
            return next(identities)

        denied = await pipe.request("apply", packet, changed, 8)
        assert denied["state"] == "account" and not log.exists()
        receipt = await pipe.request("apply", packet, verify, 8)
        assert receipt["state"] == "submitted"
        assert len(called) == 3
        # A second attempt with the same operation is never a second application.
        duplicate = await pipe.request("apply", packet, verify, 8)
        assert duplicate["state"] == "uncertain"
        assert [json.loads(line) for line in log.read_text("utf-8").splitlines()] == [
            {"group": GROUP, "message": "小王子"}
        ]
        assert "小王子" not in str(receipt) and "private" not in str(receipt)
        assert (await pipe.request("inspect", dict(target, group="22334457"), verify, 8))[
            "state"
        ] == "full"
        qq = "98765432"
        with pytest.raises(ValueError):
            await pipe.request("apply", packet, verify, 8)
        with pytest.raises(ValueError):
            await pipe.request("unknown", packet, verify, 8)
        proc.terminate()
        proc.wait(timeout=5)
        qq = QQ
        with pytest.raises(OSError):
            await pipe.request("inspect", target, verify, 8)
    finally:
        pipe.close()
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
    assert not pipe.reader.is_alive()


def test_full_windows_group_pipe(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for the group bridge")
    asyncio.run(exercise_pipe(node, tmp_path / "local-activity.jsonl"))
