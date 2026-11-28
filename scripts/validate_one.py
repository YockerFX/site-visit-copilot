"""One real cloud-validation call on a photo (needs GEMINI_API_KEY).
Run: uv run --env-file .env python -m scripts.validate_one <photo.jpg> [slot_id]"""

import argparse
from pathlib import Path

from app.pipeline.validate import validate_photo


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("photo", type=Path)
    ap.add_argument("slot_id", nargs="?", default=None)
    args = ap.parse_args()
    result = validate_photo(args.photo.read_bytes(), args.photo.name, args.slot_id, [])
    print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
