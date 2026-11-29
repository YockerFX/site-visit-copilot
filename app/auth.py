"""Bearer token authentication for /api/* routes."""

from __future__ import annotations

import hmac
import logging
import os

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse

from app import accounts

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
    """FastAPI dependency enforcing a valid Bearer API_TOKEN (or a session the middleware accepted)."""
    if getattr(request.state, "principal", None) is not None:
        return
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
        if is_api_route and not is_public_health and request.method != "OPTIONS":
            if request.method == "POST" and path in _OPEN_AUTH_PATHS:
                return await call_next(request)
            header = request.headers.get("Authorization")
            if verify_bearer_token(header):
                request.state.principal = accounts.SERVICE_PRINCIPAL
            else:
                principal = _session_principal(header)
                if principal is None:
                    return _unauthorized()
                needed = accounts.required_role(request.method, path)
                if not accounts.role_allows(principal.role, needed):
                    return JSONResponse(status_code=status.HTTP_403_FORBIDDEN, content={"detail": "Forbidden"})
                request.state.principal = principal
        return await call_next(request)


# Login and logout carry no session; logout is stateless so an expired token may still call it.
_OPEN_AUTH_PATHS = frozenset({"/api/auth/login", "/api/auth/logout"})


def _unauthorized() -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": "Unauthorized"},
        headers={"WWW-Authenticate": "Bearer"},
    )


def _session_principal(authorization: str | None) -> accounts.Principal | None:
    if not authorization:
        return None
    scheme, _, provided = authorization.strip().partition(" ")
    if scheme.lower() != "bearer" or not provided.strip():
        return None
    return accounts.verify_session_token(provided.strip())


def get_principal(request: Request) -> accounts.Principal:
    """The authenticated caller; the middleware sets it for every accepted /api request."""
    principal = getattr(request.state, "principal", None)
    if principal is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return principal
