from collections import defaultdict, deque
from collections.abc import Callable
import logging
import socket
import ssl
from threading import Lock
import time
from urllib.parse import unquote, urlparse
import uuid

from fastapi import Request

from app.core.config import get_settings
from app.core.exceptions import RateLimitError

logger = logging.getLogger("pg_connect.rate_limit")


class _RespSocketClient:
    """Minimal RESP2 client over TCP/TLS for multi-worker Redis rate limiting without extra deps."""

    def __init__(self, redis_url: str, timeout: float = 1.5) -> None:
        parsed = urlparse(redis_url)
        if parsed.scheme not in ("redis", "rediss"):
            raise ValueError(f"Unsupported Redis scheme: {parsed.scheme}")
        self.host = parsed.hostname or "127.0.0.1"
        self.port = parsed.port or 6379
        self.use_tls = parsed.scheme == "rediss"
        self.username = unquote(parsed.username) if parsed.username else None
        self.password = unquote(parsed.password) if parsed.password else None
        db_str = (parsed.path or "/0").lstrip("/")
        self.db_index = int(db_str) if db_str else 0
        self.timeout = timeout

    @staticmethod
    def _encode_command(*parts: object) -> bytes:
        chunks = [f"*{len(parts)}\r\n".encode("ascii")]
        for part in parts:
            raw = str(part).encode("utf-8")
            chunks.append(f"${len(raw)}\r\n".encode("ascii") + raw + b"\r\n")
        return b"".join(chunks)

    @staticmethod
    def _read_line(buf: socket.SocketIO) -> bytes:  # type: ignore[type-arg]
        line = buf.readline()
        if not line or not line.endswith(b"\r\n"):
            raise ConnectionError("Unexpected EOF from Redis server")
        return line[:-2]

    @classmethod
    def _read_reply(cls, buf: socket.SocketIO) -> object:  # type: ignore[type-arg]
        line = cls._read_line(buf)
        prefix, payload = line[:1], line[1:]
        if prefix == b"+":
            return payload.decode("utf-8", errors="replace")
        if prefix == b"-":
            raise RuntimeError(payload.decode("utf-8", errors="replace"))
        if prefix == b":":
            return int(payload)
        if prefix == b"$":
            length = int(payload)
            if length == -1:
                return None
            data = buf.read(length)
            crlf = buf.read(2)
            if len(data) != length or crlf != b"\r\n":
                raise ConnectionError("Truncated bulk reply from Redis")
            return data.decode("utf-8", errors="replace")
        if prefix == b"*":
            count = int(payload)
            if count == -1:
                return None
            return [cls._read_reply(buf) for _ in range(count)]
        raise RuntimeError(f"Unsupported RESP reply prefix: {prefix!r}")

    def execute_pipeline(self, commands: list[tuple[object, ...]]) -> list[object]:
        sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        try:
            if self.use_tls:
                ctx = ssl.create_default_context()
                sock = ctx.wrap_socket(sock, server_hostname=self.host)

            prep: list[tuple[object, ...]] = []
            if self.password is not None:
                if self.username:
                    prep.append(("AUTH", self.username, self.password))
                else:
                    prep.append(("AUTH", self.password))
            if self.db_index:
                prep.append(("SELECT", self.db_index))

            all_cmds = prep + commands
            payload = b"".join(self._encode_command(*cmd) for cmd in all_cmds)
            sock.sendall(payload)

            buf = sock.makefile("rb")
            try:
                replies = [self._read_reply(buf) for _ in all_cmds]
            finally:
                buf.close()
            return replies[len(prep) :]
        finally:
            sock.close()


class SlidingWindowRateLimiter:
    """Sliding-window rate limiter supporting shared Redis across workers and in-memory fallback."""

    def __init__(self) -> None:
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def _check_redis(
        self,
        *,
        redis_url: str,
        scope: str,
        key: str,
        limit: int,
        window_seconds: int,
    ) -> None:
        now_ms = int(time.time() * 1000)
        window_ms = window_seconds * 1000
        cutoff_ms = now_ms - window_ms
        redis_key = f"pgc:rl:{scope}:{key}"
        member = f"{now_ms}:{uuid.uuid4().hex}"

        client = _RespSocketClient(redis_url)
        replies = client.execute_pipeline(
            [
                ("ZREMRANGEBYSCORE", redis_key, "-inf", cutoff_ms),
                ("ZCARD", redis_key),
                ("ZADD", redis_key, now_ms, member),
                ("PEXPIRE", redis_key, window_ms + 1000),
            ]
        )
        current_count = int(replies[1])  # type: ignore[arg-type]
        if current_count >= limit:
            # Remove the speculative member so blocked retries don't extend lockout unfairly.
            try:
                client.execute_pipeline([("ZREM", redis_key, member)])
            except Exception:
                pass
            raise RateLimitError(
                f"Rate limit exceeded for {scope}; try again shortly",
                error_code="RATE_LIMIT_EXCEEDED",
            )

    def _check_memory(self, *, scope: str, key: str, limit: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        bucket_key = (scope, key)

        with self._lock:
            q = self._hits[bucket_key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                raise RateLimitError(
                    f"Rate limit exceeded for {scope}; try again shortly",
                    error_code="RATE_LIMIT_EXCEEDED",
                )
            q.append(now)

            if len(self._hits) > 2048:
                stale_keys = [
                    k
                    for k, entries in self._hits.items()
                    if not entries or entries[-1] <= cutoff
                ]
                for stale in stale_keys:
                    del self._hits[stale]

    def check(self, *, scope: str, key: str, limit: int, window_seconds: int = 60) -> None:
        redis_url = (get_settings().redis_url or "").strip()
        if redis_url:
            try:
                self._check_redis(
                    redis_url=redis_url,
                    scope=scope,
                    key=key,
                    limit=limit,
                    window_seconds=window_seconds,
                )
                return
            except RateLimitError:
                raise
            except Exception as exc:
                logger.warning(
                    "Redis rate limiter unavailable (%s); falling back to process-local limiter",
                    type(exc).__name__,
                )

        self._check_memory(scope=scope, key=key, limit=limit, window_seconds=window_seconds)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def rate_limit_dependency(
    *,
    scope: str,
    limit_getter: Callable[[], int],
    window_seconds: int = 60,
) -> Callable[[Request], None]:
    """Return a FastAPI dependency that enforces a per-IP sliding-window rate limit."""

    def _enforce(request: Request) -> None:
        client_host = request.client.host if request.client else "unknown"
        rate_limiter.check(
            scope=scope,
            key=client_host,
            limit=limit_getter(),
            window_seconds=window_seconds,
        )

    return _enforce
