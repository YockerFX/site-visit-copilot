"""Runtime-checkable typing.Protocol definitions for plug-in pipeline adapters."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any, Literal, Protocol, runtime_checkable

from app.contracts.d2_ingest import D2EventEnvelope
from app.contracts.ui_views import SSEEventPayload


@runtime_checkable
class D2InputAdapter(Protocol):
    """Plug-in adapter for multimodal field capture inputs (teammates / fixture loader / PWA)."""

    @property
    def adapter_name(self) -> str:
        """Identifier for tracing and diagnostics."""
        ...

    async def ingest_event(self, envelope: D2EventEnvelope) -> dict[str, Any]:
        """Validate, deduplicate, and enqueue a single D2EventEnvelope."""
        ...

    async def ingest_batch(
        self,
        visit_id: str,
        envelopes: list[D2EventEnvelope],
    ) -> list[dict[str, Any]]:
        """Process a batch of offline-captured D2EventEnvelope records."""
        ...


@runtime_checkable
class ClickHouseStoreProtocol(Protocol):
    """Three-tier D3 & telemetry store (ClickHouse Cloud -> local Docker -> fallback JSON)."""

    @property
    def engine_mode(self) -> Literal["cloud", "local", "fallback_json"]:
        """Active storage backend tier."""
        ...

    def warmup(self) -> dict[str, Any]:
        """Verify connectivity (SELECT 1) and return store readiness metadata."""
        ...

    def query_d3_context(
        self,
        plz: str,
        gitter_id_1km: str | None = None,
        era_bucket: str | None = None,
        *,
        lat: float | None = None,
        lon: float | None = None,
    ) -> dict[str, Any]:
        """Fetch PLZ, Zensus 1km cell, VNB TAB, statutory rules, acoustics, street twin, and live posteriors."""
        ...

    def get_calibrated_thresholds(
        self,
        min_samples: int = 20,
        target_precision: float = 0.95,
    ) -> dict[str, Any]:
        """Return empirical-conformal calibrated tau_fill thresholds from ClickHouse outcomes."""
        ...

    def record_eval_run(
        self,
        *,
        suite_id: str,
        visit_id: str,
        model_name: str,
        prompt_version: str = "d3-compiled-v1",
        field_accuracy: float = 0.0,
        flag_recall: float = 0.0,
        false_positives: int = 0,
        hallucinated_fields: int = 0,
        latency_ms: int = 0,
        cost_usd: float = 0.0,
        details_json: str = "{}",
    ) -> dict[str, Any]:
        """Persist one evaluation run summary row into ClickHouse eval_runs."""
        ...

    def record_flag_confirmation(
        self,
        visit_id: str,
        plz: str,
        era_bucket: str,
        rule_code: str,
        confirmed: bool,
    ) -> dict[str, Any]:
        """Record a live consultant flag disposition and return before/after Empirical-Bayes posterior."""
        ...

    def log_decision_event(
        self,
        call_id: str,
        visit_id: str,
        model_name: str,
        stage: str,
        question_id: str,
        question_type: str,
        predicted_label: str,
        predicted_prob: float,
        *,
        is_first_in_call: bool = True,
        call_latency_ms: int = 0,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
        baseline_all_llm_cost_usd: float = 0.0,
        is_correct: bool | None = None,
        ground_truth_label: str = "",
    ) -> dict[str, Any]:
        """Log a gemini-decision-1 or adjudicator decision event for live 10-bin ECE tracking."""
        ...

    def get_eval_summary(self, suite_id: str | None = None) -> dict[str, Any]:
        """Return live calibration (10-bin ECE), cost-saved, and leaderboard metrics."""
        ...

    def delete_visit_data(self, visit_id: str) -> dict[str, Any]:
        """GDPR right-to-erasure: delete per-visit rows while preserving anonymous regional posteriors."""
        ...


@runtime_checkable
class EventBusProtocol(Protocol):
    """Per-visit pub/sub event bus powering GET /api/visits/{id}/events SSE streams."""

    async def publish(self, event: SSEEventPayload) -> None:
        """Publish an SSEEventPayload to all subscribers of event.visit_id."""
        ...

    def subscribe(self, visit_id: str) -> AsyncIterator[SSEEventPayload]:
        """Yield live SSEEventPayload events for the given visit_id."""
        ...
