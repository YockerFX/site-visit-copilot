"""Bearer authentication and role checks for /api/* routes.

A bearer token is either a session token issued by POST /api/auth/login or the
service API_TOKEN (acts as admin, used by scripts/e2e).
"""

from __future__ import annotations

import hmac
import logging
import os
import re

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse

from app import accounts
from app.accounts import ROLE_RANK, SERVICE_PRINCIPAL, Principal

log = logging.getLogger("app.auth")

_ID = r"[^/]+"

# (method, path regex, minimum role). First match wins; see docs/DECISIONS.md.
ROLE_RULES: tuple[tuple[str, re.Pattern[str], str], ...] = tuple(
    (method, re.compile(f"^{pattern}$"), role)
    for method, pattern, role in (
        ("PATCH", rf"/api/visits/{_ID}/items/{_ID}", "planner"),
        ("PATCH", rf"/api/visits/{_ID}/flags/{_ID}", "planner"),
        ("POST", rf"/api/visits/{_ID}/requests", "planner"),
        ("GET", rf"/api/visits/{_ID}/audit-events", "planner"),
        ("GET", rf"/api/visits/{_ID}/export/{_ID}", "planner"),
        ("GET", r"/api/eval", "planner"),
        ("POST", r"/api/checklists", "admin"),
        # consultant (iPhone app) writes
        ("POST", r"/api/visits", "consultant"),
        ("POST", r"/api/visits/batch", "consultant"),
        ("POST", r"/api/d3/preview", "consultant"),
        ("POST", rf"/api/visits/{_ID}/photos", "consultant"),
        ("POST", rf"/api/visits/{_ID}/sync", "consultant"),
        ("POST", rf"/api/visits/{_ID}/submit", "consultant"),
        ("POST", r"/api/voice/.+", "consultant"),
    )
)


def required_role(method: str, path: str) -> str:
    """Lowest role allowed for a route. Unlisted reads: consultant; unlisted writes: planner."""
    method = method.upper()
    norm = path.rstrip("/") or "/"
    for rule_method, pattern, role in ROLE_RULES:
        if rule_method == method and pattern.match(norm):
            return role
    return "consultant" if method in {"GET", "HEAD"} else "planner"


def _bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    scheme, _, provided = authorization.strip().partition(" ")
    provided = provided.strip()
    if scheme.lower() != "bearer" or not provided:
        return None
    return provided


def _service_token_matches(provided: str, expected_token: str | None = None) -> bool:
    expected = os.environ.get("API_TOKEN", "") if expected_token is None else expected_token
    if not expected:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def verify_bearer_token(
    authorization: str | None,
    expected_token: str | None = None,
) -> bool:
    """Validate an Authorization: Bearer header against the service API_TOKEN."""
    provided = _bearer(authorization)
    return provided is not None and _service_token_matches(provided, expected_token)


def authenticate(authorization: str | None) -> Principal | None:
    """Resolve an Authorization header to a principal (service token or session)."""
    provided = _bearer(authorization)
    if provided is None:
        return None
    if _service_token_matches(provided):
        return SERVICE_PRINCIPAL
    return accounts.get_store().authenticate(provided)


def role_allows(principal: Principal, needed: str) -> bool:
    return ROLE_RANK.get(principal.role, 0) >= ROLE_RANK[needed]


def get_principal(request: Request) -> Principal:
    """The authenticated caller; set by the middleware. Fails closed if it is missing."""
    principal = getattr(request.state, "principal", None)
    if principal is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return principal


def require_api_token(request: Request) -> None:
    """FastAPI dependency enforcing a valid Bearer API_TOKEN."""
    if not verify_bearer_token(request.headers.get("Authorization")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _is_open(method: str, path: str) -> bool:
    return (method == "GET" and path == "/api/health") or (
        method == "POST" and path == "/api/auth/login"
    )


def configure_api_auth(app: FastAPI) -> None:
    """Protect all /api/* routes (sessions or service token) and enforce roles.

    Open: GET /api/health, POST /api/auth/login, CORS OPTIONS.
    Register before configure_security(app) so CORS headers are also applied
    to 401/403 responses.
    """
    if not os.environ.get("API_TOKEN", "").strip():
        log.warning("API_TOKEN is not set; only user sessions can access /api/* routes.")

    @app.middleware("http")
    async def enforce_bearer_auth(request: Request, call_next):
        path = request.url.path
        method = request.method.upper()
        is_api_route = path == "/api" or path.startswith("/api/")
        if not is_api_route or method == "OPTIONS" or _is_open(method, path):
            return await call_next(request)

        principal = authenticate(request.headers.get("Authorization"))
        if principal is None:
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "Unauthorized"},
                headers={"WWW-Authenticate": "Bearer"},
            )
        if not role_allows(principal, required_role(method, path)):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Forbidden"},
            )
        request.state.principal = principal
        return await call_next(request)
