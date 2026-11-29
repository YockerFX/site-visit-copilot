"""Unified FastAPI application entry point for Site Visit Copilot.

Combines:
- AI Layer + ClickHouse VisitPipeline (`app/api/routes.py`: `/api/visits/*`, `/api/d3/preview`, `/api/eval`)
- Modular Reonic Checklists (`app/checklists/router.py`: `/api/checklists/*`, used by iOS app)
- Gradium Realtime Voice AI (`app/voice.py`: `/api/voice/transcribe`, `/api/voice/speak`, `WS /api/voice/live`)

Start locally: `uv run --env-file .env uvicorn app.main:app --host 0.0.0.0 --reload`
"""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import anyio
from fastapi import FastAPI, Request

from app.api.routes import register_exception_handlers
from app.api.routes import router as api_router
from app.auth import configure_api_auth
from app.checklists.router import get_registry
from app.checklists.router import router as checklists_router
from app.contracts.common import CONTRACT_VERSION
from app.pipeline.orchestrator import VisitPipeline
from app.security import configure_security, maybe_enable_aikido_zen
from app.voice import router as voice_router

log = logging.getLogger("app.main")


def create_app(pipeline: VisitPipeline | None = None) -> FastAPI:
    """Create and configure the unified FastAPI application."""

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        maybe_enable_aikido_zen()
        active_pipeline = getattr(application.state, "pipeline", None)
        if active_pipeline is None:
            active_pipeline = VisitPipeline()
            application.state.pipeline = active_pipeline
        try:
            warmup_result = await anyio.to_thread.run_sync(active_pipeline.ch_store.warmup)
            log.info(
                "ClickHouse store warmup completed (mode=%s, ok=%s).",
                warmup_result.get("engine_mode"),
                warmup_result.get("ok"),
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("ClickHouse warmup degraded to fallback (%s).", type(exc).__name__)
        yield

    enable_docs = os.environ.get("ENABLE_DOCS", "").strip() == "1"
    application = FastAPI(
        title="Reonic Site Visit Copilot API",
        version=CONTRACT_VERSION,
        description="Unified AI Layer VisitPipeline, modular Reonic checklists, and Gradium live voice copilot.",
        lifespan=lifespan,
        docs_url="/docs" if enable_docs else None,
        redoc_url="/redoc" if enable_docs else None,
        openapi_url="/openapi.json" if enable_docs else None,
    )
    application.state.pipeline = pipeline

    @application.middleware("http")
    async def pdf_attachment_disposition(request: Request, call_next):
        response = await call_next(request)
        content_type = response.headers.get("content-type", "")
        if content_type.lower().startswith("application/pdf"):
            disp = response.headers.get("content-disposition", "")
            if disp.lower().startswith("inline"):
                response.headers["content-disposition"] = "attachment" + disp[6:]
            elif not disp:
                response.headers["content-disposition"] = "attachment"
        return response

    configure_api_auth(application)
    configure_security(application)
    register_exception_handlers(application)
    application.include_router(api_router)
    application.include_router(checklists_router)
    application.include_router(voice_router)

    @application.get("/health")
    def health() -> dict[str, object]:
        templates = get_registry().list_templates()
        active_pipeline = getattr(application.state, "pipeline", None)
        return {
            "ok": True,
            "templates_loaded": [t.id for t in templates],
            "voice_engine": "gradium-sdk",
            "ai_layer": True,
            "engine_mode": active_pipeline.ch_store.engine_mode if active_pipeline is not None else "lazy",
        }

    return application


app = create_app()
