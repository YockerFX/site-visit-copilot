import os

# Model names only here. Verified via scripts/gemini_check.py:
# gemini-4-{argon,carbon,hydrogen,neon}, gemini-3.{5,6,7,8}-flash, gemini-3.5-flash-lite
# (gemini-decision-1 is not listed in models.list()).
MODEL_VISION = os.environ.get("MODEL_VISION", "gemini-4-neon")
MODEL_FAST = os.environ.get("MODEL_FAST", "gemini-4-hydrogen")

MOCK_GEMINI = os.environ.get("MOCK_GEMINI") == "1"
THINKING_LEVEL = os.environ.get("THINKING_LEVEL") or None
