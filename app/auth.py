"""Bearer token authentication for /api/* routes."""

from __future__ import annotations

import hmac
import logging
import os

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse

log = logging.getLogger("app.auth")


def verify_bearer_token(
    authorization: str | None,
    expected_token: str | None = None,
) -> bool:
    """Validate an Authorization: Bearer header with constant-time comparison."""
    expected = os.environ.get("API_TOKEN", "") if expected_token is None else expected_token
    if not expected or not authorization:
        return False

    scheme, _, provided = authorization.strip().partition(" ")
    if scheme.lower() != "bearer" or not provided:
        return False

    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def require_api_token(request: Request) -> None:
    """FastAPI dependency enforcing a valid Bearer API_TOKEN."""
    if not verify_bearer_token(request.headers.get("Authorization")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
            headers={"WWW-Authenticate": "Bearer"},
        )


def configure_api_auth(app: FastAPI) -> None:
    """Protect all /api/* routes with Bearer token authentication.

    Only GET /api/health (and CORS OPTIONS preflight) stay open.
    Register before configure_security(app) so CORS headers are also applied
    to 401 responses.
    """
    if not os.environ.get("API_TOKEN", "").strip():
        log.warning(
            "API_TOKEN is not set; all /api/* routes (except GET /api/health) will fail closed with 401."
        )

    @app.middleware("http")
    async def enforce_bearer_auth(request: Request, call_next):
        path = request.url.path
        is_api_route = path == "/api" or path.startswith("/api/")
        is_public_health = request.method == "GET" and path == "/api/health"
        if (
            is_api_route
            and not is_public_health
            and request.method != "OPTIONS"
            and not verify_bearer_token(request.headers.get("Authorization"))
        ):
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "Unauthorized"},
                headers={"WWW-Authenticate": "Bearer"},
            )
        return await call_next(request)
