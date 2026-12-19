"""Private per-child control pipe. Nothing here binds a TCP port or reads a QQ profile."""

import asyncio
import contextlib
import json
import secrets
import threading

PREFIX = b"\x1eCBG1:"
LIMIT = 16 * 1024


class GroupPipe:
    def __init__(self, process):
        self.process = process
        self.lock = asyncio.Lock()
        self.pending = None
        self.closed = False
        self.reader = threading.Thread(target=self.read, daemon=True, name="caibao-group-replies")
        self.reader.start()

    def read(self):
        output = self.process.stdout
        try:
            while line := output.readline(LIMIT):
                # Discard all ordinary runtime output. It may contain login data.
                if not line.startswith(PREFIX) or not line.endswith(b"\n"):
                    continue
                recipient = self.pending
                if not recipient:
                    continue
                request_id, loop, queue = recipient
                try:
                    frame = json.loads(line[len(PREFIX) :])
                except (ValueError, RecursionError):
                    continue
                if isinstance(frame, dict) and frame.get("id") == request_id:
                    loop.call_soon_threadsafe(self.deliver, queue, frame)
        except (OSError, RuntimeError, ValueError):
            pass
        finally:
            self.closed = True
            recipient = self.pending
            if recipient:
                _, loop, queue = recipient
                with contextlib.suppress(RuntimeError):
                    loop.call_soon_threadsafe(self.deliver, queue, None)
            output.close()

    @staticmethod
    def deliver(queue, frame):
        if not queue.full():
            queue.put_nowait(frame)

    def send(self, frame):
        data = json.dumps(frame, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
        if len(data) >= LIMIT or self.closed:
            raise OSError("QQ pipe unavailable")
        self.process.stdin.write(data)
        self.process.stdin.flush()

    async def request(self, action, packet, verify, timeout):
        if action not in ("inspect", "apply"):
            raise ValueError("Invalid group operation")
        async with asyncio.timeout(timeout), self.lock:
            request_id = secrets.token_hex(16)
            queue = asyncio.Queue(maxsize=3)
            self.pending = (request_id, asyncio.get_running_loop(), queue)
            try:
                # Identify this QQ through the authenticated WebUI before any native call.
                identity = await verify()
                if not identity or identity != packet["qq"]:
                    raise ValueError("QQ identity changed")
                await asyncio.to_thread(
                    self.send, dict(id=request_id, action=action, identity=identity, packet=packet)
                )
                frame = await queue.get()
                approved = False
                if frame and frame.get("stage") == "verify" and action == "apply":
                    values = {k: packet[k] for k in ("qq", "group", "operation")}
                    if not all(frame.get(k) == v for k, v in values.items()):
                        raise OSError("Unexpected QQ operation")
                    approved = await verify() == identity
                    await asyncio.to_thread(
                        self.send, dict(id=request_id, action="verify", approved=approved, **values)
                    )
                    frame = await queue.get()
                if (
                    not frame
                    or frame.get("stage") != "result"
                    or not isinstance(frame.get("data"), dict)
                ):
                    raise OSError("Invalid QQ response")
                if (
                    frame["data"].get("state") in ("submitted", "rejected", "uncertain")
                    and not approved
                ):
                    raise OSError("Unverified QQ response")
                return frame["data"]
            finally:
                self.pending = None

    def close(self):
        self.closed = True
        with contextlib.suppress(OSError, ValueError):
            self.process.stdin.close()
        self.reader.join(timeout=1)
