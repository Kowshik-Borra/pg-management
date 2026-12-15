import socketserver
import threading

import pytest

from app.core.config import Settings
from app.core.exceptions import RateLimitError
from app.core.rate_limit import SlidingWindowRateLimiter


class _MiniRedisState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.zsets: dict[str, list[tuple[float, str]]] = {}


class _MiniRespHandler(socketserver.StreamRequestHandler):
    state: _MiniRedisState

    def _read_command(self) -> list[str] | None:
        header = self.rfile.readline()
        if not header:
            return None
        assert header.startswith(b"*")
        argc = int(header[1:].strip())
        parts: list[str] = []
        for _ in range(argc):
            len_line = self.rfile.readline()
            length = int(len_line[1:].strip())
            arg = self.rfile.read(length)
            self.rfile.read(2)  # CRLF
            parts.append(arg.decode("utf-8"))
        return parts

    def handle(self) -> None:
        while True:
            cmd = self._read_command()
            if cmd is None:
                break
            op = cmd[0].upper()
            if op == "ZREMRANGEBYSCORE":
                key, _, max_score = cmd[1], cmd[2], float(cmd[3])
                with self.state.lock:
                    entries = self.state.zsets.get(key, [])
                    kept = [(s, m) for (s, m) in entries if s > max_score]
                    removed = len(entries) - len(kept)
                    self.state.zsets[key] = kept
                self.wfile.write(f":{removed}\r\n".encode("ascii"))
            elif op == "ZCARD":
                key = cmd[1]
                with self.state.lock:
                    cnt = len(self.state.zsets.get(key, []))
                self.wfile.write(f":{cnt}\r\n".encode("ascii"))
            elif op == "ZADD":
                key, score, member = cmd[1], float(cmd[2]), cmd[3]
                with self.state.lock:
                    self.state.zsets.setdefault(key, []).append((score, member))
                self.wfile.write(b":1\r\n")
            elif op == "PEXPIRE":
                self.wfile.write(b":1\r\n")
            elif op == "ZREM":
                key, member = cmd[1], cmd[2]
                with self.state.lock:
                    entries = self.state.zsets.get(key, [])
                    kept = [(s, m) for (s, m) in entries if m != member]
                    self.state.zsets[key] = kept
                self.wfile.write(b":1\r\n")
            else:
                self.wfile.write(b"+OK\r\n")
            self.wfile.flush()


class _ThreadedRespServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True


def test_shared_redis_rate_limiter_across_workers_and_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    state = _MiniRedisState()

    class BoundHandler(_MiniRespHandler):
        pass

    BoundHandler.state = state

    server = _ThreadedRespServer(("127.0.0.1", 0), BoundHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        fake_settings = Settings(
            database_url="postgresql+psycopg://u:p@localhost:5432/db",
            jwt_secret_key="x" * 40,
            redis_url=f"redis://127.0.0.1:{port}/0",
        )
        monkeypatch.setattr("app.core.rate_limit.get_settings", lambda: fake_settings)

        # Simulate two independent Uvicorn worker processes sharing Redis
        worker_1 = SlidingWindowRateLimiter()
        worker_2 = SlidingWindowRateLimiter()

        worker_1.check(scope="login", key="10.0.0.1", limit=2, window_seconds=60)
        worker_2.check(scope="login", key="10.0.0.1", limit=2, window_seconds=60)
        with pytest.raises(RateLimitError):
            worker_1.check(scope="login", key="10.0.0.1", limit=2, window_seconds=60)
    finally:
        server.shutdown()
        server.server_close()

    # After Redis becomes unreachable, limiter falls back cleanly to local sliding window
    fallback_limiter = SlidingWindowRateLimiter()
    fallback_limiter.check(scope="login", key="10.0.0.2", limit=1, window_seconds=60)
    with pytest.raises(RateLimitError):
        fallback_limiter.check(scope="login", key="10.0.0.2", limit=1, window_seconds=60)
