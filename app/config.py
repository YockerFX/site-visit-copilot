import os

# Modellnamen nur hier. Verfügbar laut API (28.11.): gemini-4-{neon,carbon,hydrogen,argon}, gemini-3.8-flash. Prüfen: scripts/gemini_check.py
MODEL_VISION = os.environ.get("MODEL_VISION", "gemini-4-neon")
MODEL_FAST = os.environ.get("MODEL_FAST", "gemini-3.8-flash")

MOCK_GEMINI = os.environ.get("MOCK_GEMINI") == "1"
