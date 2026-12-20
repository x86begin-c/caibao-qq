"""Private per-child control pipe. Nothing here binds a TCP port or reads a QQ profile."""

import asyncio
import contextlib
import json
import threading

from app.group_channel import LIMIT, PREFIX, request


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
        async with asyncio.timeout(timeout), self.lock:
            queue = asyncio.Queue(maxsize=3)

            async def exchange(frame):
                self.pending = (frame["id"], asyncio.get_running_loop(), queue)
                await asyncio.to_thread(self.send, frame)
                return await queue.get()

            try:
                return await request(action, packet, verify, exchange)
            finally:
                self.pending = None

    def close(self):
        self.closed = True
        with contextlib.suppress(OSError, ValueError):
            self.process.stdin.close()
        self.reader.join(timeout=1)
