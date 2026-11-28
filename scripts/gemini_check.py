"""Einmal nach dem Setup: Key gültig? Welche Modelle gibt es wirklich? Antwortet das Modell aus config.py?
Start: uv run --env-file .env python -m scripts.gemini_check"""

import os

from google import genai

from app.config import MODEL_FAST, MODEL_VISION

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
names = sorted(m.name.removeprefix("models/") for m in client.models.list())
print("Gemini-Modelle:", *[n for n in names if "gemini" in n], sep="\n  ")
for model in {MODEL_VISION, MODEL_FAST}:
    status = "OK" if model in names else "FEHLT -> MODEL_* in .env oder app/config.py anpassen"
    print(f"{model}: {status}")
    if model in names:
        print("  Antwort:", client.models.generate_content(model=model, contents="Sag nur: bereit").text.strip())
