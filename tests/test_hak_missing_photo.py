"""HAK photo is flagged when missing although Reonic marks it optional (#91)."""

from __future__ import annotations

from pathlib import Path

import eval.eval as ev


def test_demo_visit_flags_missing_hak_photo(monkeypatch):
    monkeypatch.setenv("MOCK_GEMINI", "1")
    vdir = Path("eval/visits/demo-lindenweg")
    expected, transcript = ev.load_visit(vdir)
    intake = expected.get("intake") or {}
    out, _records, _elapsed = ev.run_through_pipeline(
        vdir,
        expected,
        transcript,
        postal_code=str(intake.get("postal_code", ev.DEFAULT_POSTAL_CODE)),
        project_scope=intake.get("project_scope", ev.DEFAULT_SCOPE),
        event_prefix="test-hak",
    )
    assert ev.flag_found({"contains": "Missing required photo: hak_photo"}, out["flags"])
