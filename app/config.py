import os

# Model names only here. Available per API (Nov 28): gemini-4-{neon,carbon,hydrogen,argon}, gemini-3.8-flash. Check: scripts/gemini_check.py
MODEL_VISION = os.environ.get("MODEL_VISION", "gemini-4-neon")
MODEL_FAST = os.environ.get("MODEL_FAST", "gemini-3.8-flash")

MOCK_GEMINI = os.environ.get("MOCK_GEMINI") == "1"
