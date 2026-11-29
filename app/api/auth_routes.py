"""POST /api/auth/login, POST /api/auth/logout, GET /api/auth/me."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import accounts
from app.accounts import Principal
from app.auth import _bearer, get_principal

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-z0-9._-]+$")
    password: str = Field(min_length=accounts.PASSWORD_MIN, max_length=accounts.PASSWORD_MAX)


def _iso(dt) -> str | None:
    return None if dt is None else dt.isoformat().replace("+00:00", "Z")


# sync handlers run in the threadpool: scrypt must not block the event loop
@router.post("/login")
def login(body: LoginRequest) -> Response:
    try:
        token, expires_at, principal = accounts.get_store().login(body.username, body.password)
    except accounts.RateLimitedError:
        # JSONResponse, not HTTPException: the contract fixes the {"detail": ...} body
        return JSONResponse(status_code=429, content={"detail": "Too many attempts, try again later"})
    except PermissionError:
        return JSONResponse(status_code=401, content={"detail": "Invalid username or password"})
    return JSONResponse(
        {"token": token, "expires_at": _iso(expires_at), "user": principal.public()}
    )


@router.post("/logout", status_code=204)
def logout(request: Request, _principal: Annotated[Principal, Depends(get_principal)]) -> Response:
    token = _bearer(request.headers.get("Authorization"))
    if token and not _principal.is_service:
        accounts.get_store().logout(token)
    return Response(status_code=204)


@router.get("/me")
def me(principal: Annotated[Principal, Depends(get_principal)]) -> dict:
    return {"user": principal.public(), "expires_at": _iso(principal.expires_at)}
