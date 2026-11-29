from app.adapters.clickhouse_store import ClickHouseStore
from app.main import DEMO_VISIT_ID, seed_demo_visit
from app.pipeline.orchestrator import VisitPipeline


def test_seed_demo_visit_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")
    pipeline = VisitPipeline(
        storage_dir=tmp_path / "visits", ch_store=ClickHouseStore(force_mode="fallback_json")
    )
    assert seed_demo_visit(pipeline) is True
    assert seed_demo_visit(pipeline) is False
    assert [v.visit_id for v in pipeline.list_visits()].count(DEMO_VISIT_ID) == 1
