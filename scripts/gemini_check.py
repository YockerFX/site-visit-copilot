"""Run once after setup: is the key valid? Which models are actually available? Does the model from config.py respond?
Run: uv run --env-file .env python -m scripts.gemini_check"""

import os

from google import genai

from app.config import MODEL_FAST, MODEL_VISION

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
names = sorted(m.name.removeprefix("models/") for m in client.models.list())
print("Gemini models:", *[n for n in names if "gemini" in n], sep="\n  ")
for model in {MODEL_VISION, MODEL_FAST}:
    status = "OK" if model in names else "MISSING -> update MODEL_* in .env or app/config.py"
    print(f"{model}: {status}")
    if model in names:
        print("  Response:", client.models.generate_content(model=model, contents="Reply only: ready").text.strip())
