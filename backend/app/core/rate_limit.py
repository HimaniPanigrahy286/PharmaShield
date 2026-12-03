from collections import defaultdict
import time

from fastapi import HTTPException, Request, status

from app.core.config import settings


class InMemoryRateLimiter:
    """Simple per-process, in-memory sliding-window rate limiter."""

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, list[float]] = defaultdict(list)

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds

        # Prune expired timestamps for all keys occasionally to prevent unbounded growth
        for k in list(self._hits.keys()):
            valid = [ts for ts in self._hits[k] if ts > cutoff]
            if valid:
                self._hits[k] = valid
            else:
                del self._hits[k]

        recent = self._hits.get(key, [])
        if len(recent) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please try again later.",
            )
        recent.append(now)
        self._hits[key] = recent

    def reset(self) -> None:
        self._hits.clear()


login_rate_limiter = InMemoryRateLimiter(
    max_requests=settings.LOGIN_RATE_LIMIT_MAX,
    window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
)

verify_rate_limiter = InMemoryRateLimiter(
    max_requests=settings.VERIFY_RATE_LIMIT_MAX,
    window_seconds=settings.VERIFY_RATE_LIMIT_WINDOW_SECONDS,
)


def extract_client_ip(request: Request) -> str:
    if settings.TRUST_PROXY:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            first_ip = forwarded.split(",")[0].strip()
            if first_ip:
                return first_ip
    return request.client.host if request.client else "unknown"


def rate_limit_login(request: Request, email: str = "") -> None:
    client_ip = extract_client_ip(request)
    key = f"{email.strip().lower()}:{client_ip}" if email else client_ip
    login_rate_limiter.check(key)


def rate_limit_verify(request: Request) -> None:
    verify_rate_limiter.check(extract_client_ip(request))
