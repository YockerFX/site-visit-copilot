"""FastAPI route layer and uniform ApiErrorResponse exception handlers."""

from __future__ import annotations

from app.api.routes import register_exception_handlers, router

__all__ = ["register_exception_handlers", "router"]
