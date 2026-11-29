"""Unit tests for eval.ab_fact_source candidate trace extraction and formatting."""

from app.pipeline.facts import CanonicalFactRecord, FactCandidate
from eval.ab_fact_source import (
    _clip_quote,
    _extract_trace,
    format_report,
    format_trace_lines,
)


def test_extract_trace_clips_quote_and_marks_winner():
    long_quote = "A" * 100
    winner = FactCandidate(
        fact_id="cand-photo-1234567890-abcdef",
        canonical_key="pv.existing_pv",
        value=False,
        source_type="photo",
        source_id="img1",
        confidence=0.91,
    )
    loser = FactCandidate(
        fact_id="cand-transcript-9876543210",
        canonical_key="pv.existing_pv",
        value=True,
        source_type="transcript",
        source_id="t1",
        confidence=0.62,
        quote=long_quote,
    )
    rec = CanonicalFactRecord(
        canonical_key="pv.existing_pv",
        candidates=[winner, loser],
        resolved_value=False,
        resolved_fact_id=winner.fact_id,
        status="resolved",
    )

    trace = _extract_trace(["pv.existing_pv", "hp.has_solar_thermal"], {"pv.existing_pv": rec})
    assert trace["hp.has_solar_thermal"] == {
        "resolved_value": None,
        "status": "missing",
        "resolved_fact_id": None,
        "candidates": [],
    }
    pv = trace["pv.existing_pv"]
    assert pv["resolved_value"] is False
    assert pv["status"] == "resolved"
    assert len(pv["candidates"]) == 2
    assert pv["candidates"][0]["won"] is True
    assert pv["candidates"][1]["won"] is False
    assert len(pv["candidates"][1]["quote"]) == 60
    assert pv["candidates"][1]["quote"].endswith("...")


def test_format_report_prints_indented_candidates_under_differs_and_wrong():
    long_quote = "Wir haben hier wirklich sehr viel Text der mehr als sechzig Zeichen lang ist."
    assert len(long_quote) > 60
    assert len(_clip_quote(long_quote) or "") <= 60

    row_diff_wrong = {
        "key": "roof.existing_systems",
        "result": "wrong",
        "trace": {
            "pv.existing_pv": {
                "resolved_value": True,
                "status": "resolved",
                "candidates": [
                    {
                        "fact_id": "c-roof-1",
                        "source_type": "photo",
                        "value": True,
                        "confidence": 0.85,
                        "won": True,
                    },
                    {
                        "fact_id": "t-seg-4",
                        "source_type": "transcript",
                        "value": False,
                        "confidence": 0.70,
                        "won": False,
                        "quote": long_quote,
                    },
                ],
            }
        },
    }
    row_diff_ok = {"key": "roof.existing_systems", "result": "ok"}
    row_both_wrong = {
        "key": "heating.age",
        "result": "wrong",
        "trace": {
            "heating.year": {
                "resolved_value": None,
                "status": "missing",
                "candidates": [],
            }
        },
    }

    results = {
        "native": {
            "demo-lindenweg": {
                "correct": 1,
                "scored": 3,
                "hallucinated": 0,
                "flag_recall": "1/1",
                "elapsed_s": 1.2,
                "flags_raised": [],
                "rows": [row_diff_wrong, row_both_wrong],
                "flag_rows": [],
            }
        },
        "ai_layer": {
            "demo-lindenweg": {
                "correct": 2,
                "scored": 3,
                "hallucinated": 0,
                "flag_recall": "1/1",
                "elapsed_s": 1.4,
                "flags_raised": [],
                "rows": [row_diff_ok, row_both_wrong],
                "flag_rows": [],
            }
        },
    }

    report = format_report(results, ["native", "ai_layer"], visits=("demo-lindenweg",))
    lines = report.splitlines()

    diff_idx = next(i for i, line in enumerate(lines) if "differs roof.existing_systems" in line)
    assert "[native] pv.existing_pv: resolved=True status=resolved" in lines[diff_idx + 1]
    assert "* photo value=True conf=0.85 id=c-roof-1" in lines[diff_idx + 2]
    assert "  transcript value=False conf=0.70 id=t-seg-4" in lines[diff_idx + 3]
    assert long_quote not in lines[diff_idx + 3]
    assert "..." in lines[diff_idx + 3]

    wrong_idx = next(i for i, line in enumerate(lines) if "wrong heating.age" in line)
    assert "(no candidates)" in lines[wrong_idx + 2]

    trace_lines = format_trace_lines(row_diff_wrong)
    assert len(trace_lines) == 3


def test_ab_fact_source_cli_parser_and_record_eval_run(tmp_path, monkeypatch):
    from eval import ab_fact_source

    parser = ab_fact_source._build_arg_parser()
    parsed = parser.parse_args(
        [
            "--modes",
            "ai_layer",
            "--write-clickhouse",
            "--clickhouse-mode",
            "fallback_json",
            "--suite-id",
            "ab-ci-suite",
            "--out",
            str(tmp_path / "ab.json"),
        ]
    )
    assert parsed.modes == "ai_layer"
    assert parsed.write_clickhouse is True
    assert parsed.clickhouse_mode == "fallback_json"
    assert parsed.suite_id == "ab-ci-suite"

    recorded = []

    class _SpyStore:
        engine_mode = "fallback_json"

        def record_eval_run(self, **kwargs):
            recorded.append(kwargs)
            return {"recorded": True}

    ok = ab_fact_source._record_ab_eval_run(
        _SpyStore(),
        suite_id="ab-ci-suite",
        visit="demo-lindenweg",
        visit_id="visit-123",
        mode="ai_layer",
        result={
            "elapsed_s": 2.5,
            "scored": 20,
            "correct": 18,
            "hallucinated": 0,
            "unscorable": 2,
            "flags_raised": ["TRGS519-CORRUGATED"],
            "flag_rows": [
                {"expected": "asbestos", "found": True},
                {"expected": "missing_hak", "found": False},
            ],
        },
    )
    assert ok is True
    assert len(recorded) == 1
    assert recorded[0]["suite_id"] == "ab-ci-suite"
    assert recorded[0]["prompt_version"] == "fact_source:ai_layer"
    assert recorded[0]["field_accuracy"] == 0.9
    assert recorded[0]["flag_recall"] == 0.5
    assert recorded[0]["latency_ms"] == 2500

    # run_visit goes through eval.common.run_through_pipeline and records the scored run.
    vdir = tmp_path / "visits" / "mini-visit"
    (vdir / "photos").mkdir(parents=True)
    (vdir / "photos" / "roof.jpg").write_bytes(b"\xff\xd8\xff\xd9")
    (vdir / "expected.json").write_text(
        '{"items": {"building.year": {"status": "filled", "value": 1972}}, '
        '"photos": {"roof.jpg": "roof_overview"}, "flags": []}',
        encoding="utf-8",
    )
    (vdir / "transcript.json").write_text(
        '{"segments": [{"speaker": "consultant", "text": "Hallo", "time_seconds": 1.0}]}',
        encoding="utf-8",
    )

    batch_calls = []

    def _fake_run_through_pipeline(vdir_arg, expected, transcript, **kwargs):
        batch_calls.append((vdir_arg.name, len(expected["photos"]), kwargs["event_prefix"]))
        return {"visit_id": "v-batch-1", "canonical_facts": [], "flags": []}, {}, 0.1

    monkeypatch.setattr(ab_fact_source, "run_through_pipeline", _fake_run_through_pipeline)
    spy_store = _SpyStore()
    recorded.clear()
    res = ab_fact_source.run_visit(
        "mini-visit",
        "ai_layer",
        visits_dir=tmp_path / "visits",
        ch_store=spy_store,
        write_clickhouse=True,
        suite_id="ab-batch-suite",
    )
    assert batch_calls == [("mini-visit", 1, "ab")]
    assert res["hallucinated"] == 0
    assert len(recorded) == 1
    assert recorded[0]["suite_id"] == "ab-batch-suite"
