"""Rate limit, request size limit and security headers."""
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse

from app import config

_hits: dict[str, deque] = defaultdict(deque)

HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
CSP = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"


_failed: dict[tuple, deque] = defaultdict(deque)


_otp_hits: dict[str, deque] = defaultdict(deque)


def otp_allowed(ip: str) -> bool:
    """At most 10 OTP requests per hour from one address, to stop SMS flooding."""
    if len(_otp_hits) > 10_000:
        _otp_hits.clear()
    q = _otp_hits[ip]
    while q and time.monotonic() - q[0] > 3600:
        q.popleft()
    if len(q) >= 10:
        return False
    q.append(time.monotonic())
    return True


def reset_limits() -> None:
    _hits.clear()
    _otp_hits.clear()
    _failed.clear()


def login_blocked(key: tuple) -> bool:
    """True after 5 wrong passwords in 15 minutes."""
    q = _failed[key]
    while q and time.monotonic() - q[0] > 900:
        q.popleft()
    return len(q) >= 5


def login_failed(key: tuple) -> None:
    if len(_failed) > 10_000:
        _failed.clear()
    _failed[key].append(time.monotonic())


def _too_many(ip: str) -> bool:
    now = time.monotonic()
    if len(_hits) > 10_000:  # stop memory growing without limit
        _hits.clear()
    q = _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= config.RATE_LIMIT_PER_MINUTE:
        return True
    q.append(now)
    return False


def _check(request: Request):
    ip = request.client.host if request.client else "unknown"
    # Static page loads include many fonts, icons and stylesheets. Count API traffic only.
    if not request.url.path.startswith("/app/") and _too_many(ip):
        return JSONResponse({"detail": "Too many requests. Try again in a minute."}, 429)
    if request.method in ("POST", "PUT", "PATCH"):
        length = request.headers.get("content-length", "")
        if not length.isdigit():
            return JSONResponse({"detail": "Content-Length required"}, 411)
        if int(length) > config.MAX_BODY_BYTES:
            return JSONResponse({"detail": "Request too large"}, 413)
    return None


async def security_middleware(request: Request, call_next):
    response = _check(request) or await call_next(request)
    response.headers.update(HEADERS)
    if request.url.path not in ("/docs", "/openapi.json"):
        response.headers["Content-Security-Policy"] = CSP
    return response
