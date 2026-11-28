"""FastAPI application factory and uvicorn ASGI entrypoint for Reonic Site Visit Copilot."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import anyio
from fastapi import FastAPI

from app.api.routes import register_exception_handlers, router
from app.contracts.common import CONTRACT_VERSION
from app.pipeline.orchestrator import VisitPipeline
from app.security import configure_security, maybe_enable_aikido_zen

log = logging.getLogger("app.main")


def create_app(pipeline: VisitPipeline | None = None) -> FastAPI:
    """Create and configure a FastAPI application wired to a VisitPipeline instance."""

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

    application = FastAPI(
        title="Reonic Site Visit Copilot API",
        version=CONTRACT_VERSION,
        lifespan=lifespan,
    )
    application.state.pipeline = pipeline
    configure_security(application)
    register_exception_handlers(application)
    application.include_router(router)
    return application


app = create_app()
