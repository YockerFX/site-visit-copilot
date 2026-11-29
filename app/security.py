"""FastAPI security baseline (CORS, HTTP security headers, upload validation, PII redaction).

Keeps static analysis (Aikido SAST / ruff S) and runtime upload guards clean.
"""

from __future__ import annotations

import hmac
import importlib
import logging
import os
import re
import shutil
import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import MAX_AUDIO_UPLOAD_BYTES, MAX_IMAGE_UPLOAD_BYTES

log = logging.getLogger("security")

DEFAULT_ALLOWED_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)

SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(self), microphone=(self), geolocation=()",
    "Content-Security-Policy": "default-src 'self'",
}

CSP_EXEMPT_PATHS: frozenset[str] = frozenset({"/docs", "/redoc", "/docs/oauth2-redirect"})

ALLOWED_CORS_HEADERS: list[str] = [
    "Authorization",
    "Content-Type",
    "Idempotency-Key",
    "Last-Event-ID",
    "X-Request-Id",
    "X-Client-Surface",
]

ALLOWED_UPLOAD_SUFFIXES: frozenset[str] = frozenset(
    {
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
        ".heic",
        ".pdf",
        ".m4a",
        ".wav",
        ".webm",
        ".mp3",
        ".ogg",
    }
)

_SUFFIX_TO_EXPECTED_MIMES: dict[str, frozenset[str]] = {
    ".jpg": frozenset({"image/jpeg"}),
    ".jpeg": frozenset({"image/jpeg"}),
    ".png": frozenset({"image/png"}),
    ".webp": frozenset({"image/webp"}),
    ".heic": frozenset({"image/heic"}),
    ".pdf": frozenset({"application/pdf"}),
    ".wav": frozenset({"audio/wav"}),
    ".ogg": frozenset({"audio/ogg"}),
    ".mp3": frozenset({"audio/mpeg"}),
    ".webm": frozenset({"audio/webm"}),
    ".m4a": frozenset({"audio/mp4"}),
}

_HEIC_BRANDS: tuple[bytes, ...] = (b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1")
_M4A_BRANDS: tuple[bytes, ...] = (b"M4A ", b"M4B ", b"isom", b"mp42", b"mp41")

PII_REDACT_KEYS: frozenset[str] = frozenset(
    {
        "customer_dob",
        "date_of_birth",
        "street_address",
        "customer_name",
        "homeowner_name",
        "phone",
        "email",
    }
)

# Matched per key token (split on _ . -), not as substrings: schema keys such as `name`,
# `filename`, `vnb_name`, `meeting_name` or `street_twin` must survive snapshot redaction.
_PII_TOKENS: frozenset[str] = frozenset(
    {"phone", "mobile", "email", "mail", "dob", "birth", "birthday", "iban", "address", "addr"}
)
_PII_NAME_OWNERS: frozenset[str] = frozenset(
    {"customer", "homeowner", "owner", "contact", "person", "first", "last", "full", "given", "family"}
)
_KEY_SPLIT_RE: re.Pattern[str] = re.compile(r"[_.\-]+")


def is_pii_key(key: str) -> bool:
    """True for keys that hold contact data (e.g. customer_name, homeowner_phone, email)."""
    low = str(key).lower()
    if low in PII_REDACT_KEYS:
        return True
    tokens = [t for t in _KEY_SPLIT_RE.split(low) if t]
    if any(t in _PII_TOKENS for t in tokens):
        return True
    if tokens and tokens[-1] in {"street", "contact"}:  # home_street, emergency_contact; not street_twin
        return True
    return len(tokens) >= 2 and tokens[-1] == "name" and tokens[0] in _PII_NAME_OWNERS

_EMAIL_RE: re.Pattern[str] = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)

_PHONE_RE: re.Pattern[str] = re.compile(
    r"(?<!\w)(?:"
    r"\+\d{1,3}(?:[\s./-]?\(?\d{1,4}\)?){2,5}"
    r"|\(0?\d{2,5}\)[\s./-]?\d{2,4}(?:[\s./-]?\d{2,6}){1,3}"
    r"|0\d{1,4}[\s./-]\d{2,4}(?:[\s./-]?\d{2,6}){0,3}"
    r"|0\d{6,14}"
    r"|\d{3}[\s.-]\d{3}[\s.-]\d{4}"
    r")(?!\w)"
)

_ISO_DATE_RE: re.Pattern[str] = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def get_allowed_origins() -> list[str]:
    """Return explicit CORS origins from ALLOWED_ORIGINS env var."""
    raw = os.environ.get("ALLOWED_ORIGINS", "")
    origins = [o.strip() for o in raw.split(",") if o.strip()] or list(DEFAULT_ALLOWED_ORIGINS)
    if "*" in origins:
        raise ValueError("Wildcard '*' is not allowed in ALLOWED_ORIGINS with credentials enabled.")
    return origins


def configure_security(app: FastAPI) -> None:
    """Attach explicit CORS policy and defensive HTTP security headers."""
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_allowed_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=list(ALLOWED_CORS_HEADERS),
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


def verify_bearer_token(
    authorization: str | None,
    *,
    raise_on_unconfigured: bool = True,
) -> bool:
    """Validate Authorization: Bearer <API_TOKEN> using constant-time comparison."""
    expected = os.environ.get("API_TOKEN", "").strip()
    if not expected:
        if raise_on_unconfigured:
            raise HTTPException(status_code=503, detail="API_TOKEN is not configured on the server.")
        return False
    if not authorization:
        return False
    scheme, _, provided = authorization.strip().partition(" ")
    token = provided.strip()
    if scheme.lower() != "bearer" or not token:
        return False
    return hmac.compare_digest(token.encode("utf-8"), expected.encode("utf-8"))


def require_api_token(request: Request, authorization: Annotated[str | None, Header()] = None) -> None:
    """FastAPI dependency enforcing bearer auth on protected /api/* routes.

    A session already accepted (and role-checked) by the auth middleware passes as well.
    """
    if getattr(request.state, "principal", None) is not None:
        return
    if not verify_bearer_token(authorization):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _reject_appledouble(filename: str) -> None:
    basename = Path(filename).name
    if not basename or basename.startswith("._"):
        raise ValueError(f"Rejected hidden or macOS AppleDouble sidecar filename: {basename!r}")


def safe_upload_path(
    base_dir: Path,
    original_filename: str,
    *,
    allowed_suffixes: frozenset[str] = ALLOWED_UPLOAD_SUFFIXES,
) -> Path:
    """Build a UUID upload path under base_dir, rejecting traversal, sidecars, and unsafe extensions."""
    _reject_appledouble(original_filename)
    suffix = Path(original_filename).suffix.lower()
    if suffix not in allowed_suffixes:
        raise ValueError(f"Unsupported upload extension: {suffix!r}")
    root = base_dir.resolve()
    target = (root / f"{uuid.uuid4().hex}{suffix}").resolve()
    if not target.is_relative_to(root):
        raise ValueError("Resolved upload path escapes base directory.")
    return target


def _detect_magic_mime(data: bytes) -> str | None:
    """Detect canonical MIME type from leading file magic bytes using stdlib only."""
    if len(data) < 4:
        return None
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio/wav"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"OggS"):
        return "audio/ogg"
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "audio/webm"
    if data.startswith(b"ID3") or (
        len(data) >= 2 and data[0] == 0xFF and data[1] in (0xFB, 0xF3, 0xF2, 0xFA)
    ):
        return "audio/mpeg"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        brand_window = data[8:24]
        if any(brand in brand_window for brand in _HEIC_BRANDS):
            return "image/heic"
        if any(brand in brand_window for brand in _M4A_BRANDS):
            return "audio/mp4"
    return None


def sniff_media_mime(data: bytes, filename: str) -> str:
    """Verify upload magic bytes against the allowed extension and return canonical MIME type."""
    _reject_appledouble(filename)
    suffix = Path(filename).suffix.lower()
    expected_mimes = _SUFFIX_TO_EXPECTED_MIMES.get(suffix)
    if expected_mimes is None:
        raise ValueError(f"Unsupported upload extension: {suffix!r}")
    if not data:
        raise ValueError("Upload payload is empty.")

    detected = _detect_magic_mime(data)
    if detected is None:
        raise ValueError(f"Unrecognized or unsupported file magic bytes for {suffix!r} upload.")
    if detected not in expected_mimes:
        raise ValueError(
            f"Spoofed or mismatched upload: extension {suffix!r} does not match magic MIME {detected!r}."
        )
    return detected


def max_upload_bytes() -> int:
    """Upload size limit: MAX_UPLOAD_MB from the environment, else the configured default."""
    raw = os.environ.get("MAX_UPLOAD_MB", "").strip()
    if raw:
        try:
            mb = float(raw)
        except ValueError:
            mb = 0.0
        if mb > 0:
            return int(mb * 1024 * 1024)
    return MAX_IMAGE_UPLOAD_BYTES


def validate_upload_bytes(
    data: bytes,
    filename: str,
    max_bytes: int | None = None,
) -> str:
    """Validate upload filename, magic bytes, and size limit; return verified MIME type."""
    mime_type = sniff_media_mime(data, filename)
    limit = max_bytes
    if limit is None:
        limit = MAX_AUDIO_UPLOAD_BYTES if mime_type.startswith("audio/") else max_upload_bytes()
    if len(data) > limit:
        raise ValueError(f"Upload exceeds maximum allowed size ({len(data)} > {limit} bytes).")
    return mime_type


def _replace_phone(match: re.Match[str]) -> str:
    candidate = match.group(0)
    if _ISO_DATE_RE.match(candidate):
        return candidate
    digit_count = sum(ch.isdigit() for ch in candidate)
    if 7 <= digit_count <= 15:
        return "[REDACTED]"
    return candidate


def redact_pii_text(text: str) -> str:
    """Scrub e-mail addresses and phone numbers from free-text values."""
    scrubbed = _EMAIL_RE.sub("[REDACTED]", text)
    return _PHONE_RE.sub(_replace_phone, scrubbed)


def _redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        return redact_pii_dict(value)
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact_value(item) for item in value)
    if isinstance(value, str):
        return redact_pii_text(value)
    return value


def redact_pii_dict(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a deep copy of `payload` with PII keys and free-text contact data scrubbed."""
    redacted: dict[str, Any] = {}
    for key, value in payload.items():
        if is_pii_key(str(key)) and not isinstance(value, (dict, list, tuple)):
            redacted[key] = "[REDACTED]" if value not in (None, "") else value
        else:
            redacted[key] = _redact_value(value)
    return redacted


def maybe_enable_aikido_zen() -> bool:
    """Opt-in runtime protection hook for Aikido Zen when AIKIDO_TOKEN is configured."""
    token = os.getenv("AIKIDO_TOKEN", "").strip()
    if not token:
        return False
    try:
        zen = importlib.import_module("aikido_zen")
    except ImportError:
        log.info("aikido_zen package not installed; skipping runtime protection hook.")
        return False
    protect = getattr(zen, "protect", None)
    if callable(protect):
        protect()
        log.info("Aikido Zen runtime protection enabled.")
        return True
    return False


_ERASE_VISIT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def erase_visit_data(visit_id: str, visits_root: Path) -> bool:
    """Delete all stored photos, transcripts, and results for a visit (GDPR erasure)."""
    if not isinstance(visit_id, str) or not _ERASE_VISIT_ID_RE.fullmatch(visit_id):
        raise ValueError(f"Invalid visit_id: {visit_id!r}")

    root = visits_root.resolve()
    visit_dir = (root / visit_id).resolve()
    visit_json = (root / f"{visit_id}.json").resolve()
    if (
        visit_dir == root
        or visit_dir.parent != root
        or not visit_dir.is_relative_to(root)
        or visit_json == root
        or visit_json.parent != root
        or not visit_json.is_relative_to(root)
    ):
        raise ValueError("Resolved visit path escapes visits root directory.")

    removed = False
    if visit_dir.is_dir():
        shutil.rmtree(visit_dir)
        removed = True
    if visit_json.is_file():
        visit_json.unlink()
        removed = True
    return removed
