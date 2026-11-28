"""Standard site-visit slot catalog and fact-key vocabulary used by AI-layer extractors."""

import json
from pathlib import Path

_DIR = Path(__file__).parent


def load_form(version: str = "1") -> dict:
    """Load the standard capture slot definitions (photo & question slots)."""
    return json.loads((_DIR / f"standard_v{version}.json").read_text(encoding="utf-8"))


def load_fact_keys(version: str = "1") -> dict:
    """Value vocabulary per fact key plus choice-answer mapping (shared by phone and cloud)."""
    return json.loads((_DIR / f"fact_keys_v{version}.json").read_text(encoding="utf-8"))
