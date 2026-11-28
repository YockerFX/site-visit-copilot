import os

# Model names only here. IDs per Google's Big Berlin Gemini 4 builder guide: gemini-4-{carbon,neon,hydrogen,argon},
# gemini-3.5-flash-lite, gemini-decision-1. gemini-3.8-flash is not listed there. Check: scripts/gemini_check.py
MODEL_VISION = os.environ.get("MODEL_VISION", "gemini-4-neon")
MODEL_FAST = os.environ.get("MODEL_FAST", "gemini-4-hydrogen")

MOCK_GEMINI = os.environ.get("MOCK_GEMINI") == "1"
