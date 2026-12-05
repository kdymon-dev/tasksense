from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.core.config import settings

# Keyed by `request.client.host`. Behind a reverse proxy uvicorn must run with --proxy-headers and
# --forwarded-allow-ips; we never read X-Forwarded-For ourselves, since any client can forge it.
# Options are passed explicitly, so RATELIMIT_* keys in .env don't change them silently.
limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=settings.rate_limit_storage_uri,
    strategy="fixed-window",
    in_memory_fallback_enabled=True,
    headers_enabled=True,
)


def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> Response:
    """429 with Retry-After; same `detail` shape as other API errors.

    Mirrors slowapi's `_rate_limit_exceeded_handler`, which answers with an `error` key instead.
    """
    response = JSONResponse(
        {"detail": f"Rate limit exceeded: {exc.detail}"},
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
    )
    return limiter._inject_headers(response, request.state.view_rate_limit)
