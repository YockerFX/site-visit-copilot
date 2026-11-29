"""Fixed standard form and trigger rules, shipped to the phone in the visit packet."""

import json
from pathlib import Path

_DIR = Path(__file__).parent


def load_form(version: str = "1") -> dict:
    return json.loads((_DIR / f"standard_v{version}.json").read_text(encoding="utf-8"))


def load_rules(version: str = "1") -> list[dict]:
    return json.loads((_DIR / f"trigger_rules_v{version}.json").read_text(encoding="utf-8"))


def load_fact_keys(version: str = "1") -> dict:
    """Value vocabulary per fact key plus choice-answer mapping (shared by phone, cloud and rules)."""
    return json.loads((_DIR / f"fact_keys_v{version}.json").read_text(encoding="utf-8"))


def load_reonic_map(version: str = "1") -> dict:
    """Reonic checklist item id -> how its value is derived from facts (enum option, bool, text, photo slots)."""
    return json.loads((_DIR / f"reonic_map_v{version}.json").read_text(encoding="utf-8"))
