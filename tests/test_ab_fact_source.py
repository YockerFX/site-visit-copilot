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
