import os

# Modellnamen nur hier. IDs per `scripts/gemini_check.py` gegen die API prüfen, nicht raten.
MODEL_VISION = os.environ.get("MODEL_VISION", "gemini-3.1-pro-preview")
MODEL_FAST = os.environ.get("MODEL_FAST", "gemini-3.1-flash-preview")

MOCK_GEMINI = os.environ.get("MOCK_GEMINI") == "1"
