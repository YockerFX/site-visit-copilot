"""Missing required photos become flags once capture started; D3 priors never duplicate rule flags."""

from __future__ import annotations

import io
from collections import Counter

from PIL import Image

from app.adapters.clickhouse_store import ClickHouseStore
from app.contracts.ui_views import D1Intake
from app.pipeline.orchestrator import VisitPipeline


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (120, 120, 120)).save(buf, format="JPEG")
    return buf.getvalue()


def test_missing_photo_flags_and_no_duplicate_rule_codes(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_GEMINI", "1")
    pipeline = VisitPipeline(
        storage_dir=tmp_path / "visits", ch_store=ClickHouseStore(force_mode="fallback_json")
    )
    visit = pipeline.create_visit(
        D1Intake(postal_code="86150", construction_year=1968, project_scope=["pv", "heat_pump"])
    )
    before = pipeline.get_checklist_y(visit.visit_id)
    assert not any(f.reason == "missing_photo" for f in before.flags)

    pipeline.store_photo(visit.visit_id, data=_jpeg(), filename="roof.jpg")
    after = pipeline.get_checklist_y(visit.visit_id)

    missing = [f for f in after.flags if f.reason == "missing_photo"]
    assert missing, "required photo slots should be flagged once a photo exists"
    codes = Counter(f.rule_code for f in after.flags if f.rule_code and f.reason != "missing_photo")
    assert all(n == 1 for n in codes.values()), codes
