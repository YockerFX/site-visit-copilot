"""German yes/no on Denkmalschutz must not flip (#90)."""

from __future__ import annotations

import pytest

from app.contracts.d2_ingest import TranscriptSegmentIn
from app.pipeline.d2_ingest import D2Ingestor
from app.pipeline.facts import CanonicalFactStore


def _listed_values(lines: list[tuple[str, str]]) -> list[str]:
    segs = [
        TranscriptSegmentIn(segment_index=i, time_seconds=float(i), speaker=who, speaker_role=role, text=text)
        for i, (who, text) in enumerate(lines)
        for role in [("consultant" if who == "Consultant" else "homeowner")]
    ]
    candidates = D2Ingestor()._extract_deterministic_segments(
        segments=segs, roles={s.speaker: s.speaker_role for s in segs}, source_type="transcript", source_id_prefix="t"
    )
    return [c.value for c in candidates if c.canonical_key == "building.is_listed_heritage"]


@pytest.mark.parametrize(
    ("lines", "want"),
    [
        ([("Consultant", "Steht das Haus unter Denkmalschutz?"), ("Owner", "Nein, kein Denkmalschutz.")], "No"),
        ([("Consultant", "Steht das Haus unter Denkmalschutz?"), ("Owner", "Nein, nein, ganz normales Haus.")], "No"),
        ([("Owner", "Und es steht unter Denkmalschutz, das muss ich gleich sagen.")], "Yes"),
    ],
)
def test_listed_german_negation(lines, want):
    assert set(_listed_values(lines)) == {want}
