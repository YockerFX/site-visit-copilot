"""Local tool: run transcript fact extraction against the real Gemini client and print the result.
Usage: uv run --env-file .env python -m scripts.extract_transcript data/reonic/transcript-1.json"""

import argparse
import json
import sys
from pathlib import Path

from app.pipeline.transcript import extract_transcript

DATA_DIR = (Path(__file__).resolve().parent.parent / "data").resolve()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("path", type=Path)
    args = ap.parse_args()

    path = args.path.resolve()
    if not path.is_relative_to(DATA_DIR) or not path.is_file():
        print(f"path must be an existing file inside {DATA_DIR}", file=sys.stderr)
        return 2
    transcript = json.loads(path.read_text(encoding="utf-8"))
    res = extract_transcript(transcript)
    out = {
        "speaker_roles": res.speaker_roles,
        "chunks": res.chunks,
        "dropped": res.dropped,
        "facts": [
            {
                "key": f.key,
                "value": f.value,
                "segment": f.evidence[0].segment,
                "quote": f.evidence[0].quote,
                "confidence": f.confidence,
            }
            for f in res.facts
        ],
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
