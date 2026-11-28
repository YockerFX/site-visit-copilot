"""FastAPI security baseline (CORS, HTTP security headers, safe upload paths).

Keeps static analysis (Aikido SAST) and header checks clean from the start.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

DEFAULT_ALLOWED_ORIGINS = ("http://localhost:5173", "http://localhost:3000")

SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": "default-src 'self'",
}

CSP_EXEMPT_PATHS: frozenset[str] = frozenset({"/docs", "/redoc", "/docs/oauth2-redirect"})

ALLOWED_UPLOAD_SUFFIXES: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".png", ".webp", ".heic", ".m4a", ".wav", ".webm", ".mp3"}
)


def get_allowed_origins() -> list[str]:
    """Return explicit CORS origins from ALLOWED_ORIGINS env var."""
    raw = os.environ.get("ALLOWED_ORIGINS", "")
    origins = [o.strip() for o in raw.split(",") if o.strip()] or list(DEFAULT_ALLOWED_ORIGINS)
    if "*" in origins:
        raise ValueError("Wildcard '*' is not allowed in ALLOWED_ORIGINS.")
    return origins


def configure_security(app: FastAPI) -> None:
    """Attach explicit CORS policy and defensive HTTP security headers."""
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_allowed_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        skip_csp = request.url.path in CSP_EXEMPT_PATHS
        for header, value in SECURITY_HEADERS.items():
            # Swagger UI and ReDoc load CDN assets and inline scripts that strict CSP blocks.
            if skip_csp and header == "Content-Security-Policy":
                continue
            response.headers.setdefault(header, value)
        proto = request.headers.get("x-forwarded-proto", request.url.scheme)
        if proto == "https":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


def safe_upload_path(
    base_dir: Path,
    original_filename: str,
    *,
    allowed_suffixes: frozenset[str] = ALLOWED_UPLOAD_SUFFIXES,
) -> Path:
    """Build a UUID upload path under base_dir, rejecting path traversal and unsafe extensions."""
    suffix = Path(original_filename).suffix.lower()
    if suffix not in allowed_suffixes:
        raise ValueError(f"Unsupported upload extension: {suffix!r}")
    root = base_dir.resolve()
    target = (root / f"{uuid.uuid4().hex}{suffix}").resolve()
    if not target.is_relative_to(root):
        raise ValueError("Resolved upload path escapes base directory.")
    return target
