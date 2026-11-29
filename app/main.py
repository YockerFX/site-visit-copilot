"""FastAPI application factory and uvicorn ASGI entrypoint for Reonic Site Visit Copilot."""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import anyio
from fastapi import FastAPI, Request

from app.api.routes import register_exception_handlers, router
from app.auth import configure_api_auth
from app.checklists import get_registry
from app.checklists import router as checklists_router
from app.contracts.common import CONTRACT_VERSION, ProjectScope
from app.contracts.ui_views import D1Intake
from app.pipeline.orchestrator import VisitPipeline
from app.security import configure_security, maybe_enable_aikido_zen
from app.voice import router as voice_router

log = logging.getLogger("app.main")

DEMO_VISIT_ID = "demo-lindenweg"


def seed_demo_visit(pipeline: VisitPipeline) -> bool:
    """Create the fictional demo visit once so the iPhone app and backoffice see it in live mode."""
    if pipeline.has_visit(DEMO_VISIT_ID):
        return False
    pipeline.create_visit(
        D1Intake(
            postal_code="86150",
            construction_year=1968,
            project_scope=[ProjectScope.PV, ProjectScope.BATTERY, ProjectScope.HEAT_PUMP],
            street_address="Lindenweg 7",
            city="Augsburg",
        ),
        visit_id=DEMO_VISIT_ID,
    )
    return True


def _retention_days() -> int | None:
    """VISIT_RETENTION_DAYS (GDPR #47): unset or invalid means keep visits indefinitely."""
    raw = os.environ.get("VISIT_RETENTION_DAYS", "").strip()
    if not raw:
        return None
    try:
        days = int(raw)
    except ValueError:
        log.warning("VISIT_RETENTION_DAYS is not an integer; retention disabled.")
        return None
    return days if days > 0 else None


def create_app(pipeline: VisitPipeline | None = None) -> FastAPI:
    """Create and configure a FastAPI application wired to a VisitPipeline instance."""

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        # Visit photos, transcripts and caches are owner-only on disk (0600 files, 0700 dirs).
        os.umask(0o077)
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
        retention_days = _retention_days()
        if retention_days is not None:
            erased = await anyio.to_thread.run_sync(
                active_pipeline.erase_visits_older_than, retention_days
            )
            log.info("Retention: erased %d visit(s) older than %d days.", len(erased), retention_days)
        # Opt-in so tests and fresh stores stay empty unless the demo asks for the seed.
        if os.environ.get("SEED_DEMO_VISIT", "").strip() == "1":
            seeded = await anyio.to_thread.run_sync(seed_demo_visit, active_pipeline)
            log.info("Demo visit %s %s.", DEMO_VISIT_ID, "seeded" if seeded else "already present")
        yield

    enable_docs = os.environ.get("ENABLE_DOCS", "").strip() == "1"
    application = FastAPI(
        title="Reonic Site Visit Copilot API",
        version=CONTRACT_VERSION,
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

    application.include_router(router)
    application.include_router(checklists_router)
    application.include_router(voice_router)

    @application.get("/health")
    async def health() -> dict[str, object]:
        active_pipeline = getattr(application.state, "pipeline", None)
        return {
            "status": "ok",
            "ok": True,
            "voice_engine": "gradium-sdk",
            "ai_layer": True,
            "engine_mode": (
                active_pipeline.ch_store.engine_mode if active_pipeline is not None else "fallback_json"
            ),
            "templates_loaded": len(get_registry().list_templates()),
        }

    return application


app = create_app()
