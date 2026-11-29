"""End-to-end check over HTTP against a running backend (demo path steps 1-3).

Creates a visit, uploads the visit's photos with their capture slot, sends the transcript via
/sync, reads checklist-y, adds the later photo (missing house-connection box) and checks that
the checklist changes, then fetches the strict Reonic export. Exit code 0 only if every check
passes. Stdlib only; prints rule codes, counts and timings, never transcript text or keys.

Usage: uv run python scripts/e2e_check.py [--base http://127.0.0.1:8011]
                                          [--visit eval/visits/demo-lindenweg] [--allow-mock]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

TIMEOUT_S = 180


def _request(
    method: str,
    url: str,
    body: bytes | None = None,
    ctype: str | None = None,
    *,
    auth: bool = True,
) -> Any:
    # Parse instead of startswith: "http://localhost.evil.com" or "http://127.0.0.1@evil.com" must fail.
    parts = urlsplit(url)
    if parts.scheme != "http" or parts.username or parts.hostname not in ("127.0.0.1", "localhost"):
        raise ValueError("e2e_check only talks to a local backend")
    req = urllib.request.Request(url, data=body, method=method)  # noqa: S310 - scheme/host checked above
    if ctype:
        req.add_header("Content-Type", ctype)
    if auth:
        token = os.environ.get("API_TOKEN", "").strip()
        if token:
            req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:  # noqa: S310 - local backend only
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read()[:300].decode("utf-8", "replace")
        raise RuntimeError(f"{method} {url} -> HTTP {exc.code}: {detail}") from exc
    return json.loads(raw) if raw else None


def get(base: str, path: str, *, auth: bool = True) -> Any:
    return _request("GET", base + path, auth=auth)


def post_json(base: str, path: str, payload: dict) -> Any:
    return _request("POST", base + path, json.dumps(payload).encode(), "application/json")


def post_photo(base: str, visit_id: str, photo: Path, slot: str) -> Any:
    boundary = uuid.uuid4().hex
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="hint_part_id"\r\n\r\n{slot}\r\n'.encode(),
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{photo.name}"\r\n'
            "Content-Type: image/jpeg\r\n\r\n"
        ).encode()
        + photo.read_bytes()
        + b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    return _request(
        "POST", f"{base}/api/visits/{visit_id}/photos", b"".join(parts), f"multipart/form-data; boundary={boundary}"
    )


def post_photos_batch(base: str, visit_id: str, photos: list[tuple[Path, str]]) -> Any:
    """Upload multiple photos in a single parallel HTTP batch request (inherits Bearer auth)."""
    boundary = uuid.uuid4().hex
    parts: list[bytes] = []
    for photo, slot in photos:
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="hint_part_ids"\r\n\r\n{slot}\r\n'.encode()
        )
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="files"; filename="{photo.name}"\r\n'
                "Content-Type: image/jpeg\r\n\r\n"
            ).encode()
            + photo.read_bytes()
            + b"\r\n"
        )
    parts.append(f"--{boundary}--\r\n".encode())
    return _request(
        "POST",
        f"{base}/api/visits/{visit_id}/photos/batch",
        b"".join(parts),
        f"multipart/form-data; boundary={boundary}",
    )


def flag_codes(view: dict) -> dict[str, list[dict]]:
    # one rule code can appear several times (e.g. the build-year prior and the photo finding)
    out: dict[str, list[dict]] = {}
    for f in view.get("flags", []):
        out.setdefault(f.get("rule_code", ""), []).append(f)
    return out


def has_photo_evidence(flags: list[dict] | None) -> bool:
    return any(p.get("source_type") == "photo" for f in flags or [] for p in f.get("provenance", []))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8011")
    ap.add_argument("--visit", type=Path, default=Path("eval/visits/demo-lindenweg"))
    ap.add_argument("--allow-mock", action="store_true", help="do not fail when the backend runs MOCK_GEMINI")
    args = ap.parse_args()
    base = args.base.rstrip("/")
    expected = json.loads((args.visit / "expected.json").read_text(encoding="utf-8"))
    transcript = json.loads((args.visit / "transcript.json").read_text(encoding="utf-8"))
    results: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, note: str = "") -> None:
        results.append((name, ok, note))
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}{'  - ' + note if note else ''}")

    health = get(base, "/api/health", auth=False)
    print(f"backend: ok={health.get('ok')}")
    check("health endpoint reachable", bool(health.get("ok")))

    t0 = time.perf_counter()
    year = expected["items"].get("building.year", {}).get("value")
    view = post_json(base, "/api/visits", {
        "postal_code": "68159",
        "construction_year": year,
        "project_scope": ["pv", "battery", "heat_pump"],
        "visit_label": expected.get("visit_id", args.visit.name),
    })
    vid = view["visit_id"]
    batch_items = [(args.visit / "photos" / name, slot) for name, slot in expected["photos"].items()]
    print(f"\n1. visit {vid} created; uploading {len(batch_items)} photos in parallel batch")
    t = time.perf_counter()
    post_photos_batch(base, vid, batch_items)
    print(f"   batch ({len(batch_items)} photos) {time.perf_counter() - t:5.1f}s")

    payload = dict(transcript, source="external_stt")
    t = time.perf_counter()
    post_json(base, f"/api/visits/{vid}/sync", {"events": [{
        "event_id": f"e2e-{vid}-t1", "visit_id": vid, "idempotency_key": f"{vid}:transcript:1",
        "client_seq": 1, "event_kind": "transcript_chunk", "payload": payload,
    }]})
    print(f"   transcript ({len(transcript['segments'])} segments) {time.perf_counter() - t:5.1f}s")

    print("\n2. checklist fills itself")
    view = get(base, f"/api/visits/{vid}/checklist-y")
    facts = view.get("canonical_facts", [])
    # photo_slot.* entries only record which slot a photo was taken for; they are not extraction
    facts = [f for f in facts if not str(f.get("canonical_key", "")).startswith("photo_slot.")]
    badges = [p for f in facts for p in f.get("provenance", [])]
    with_bbox = [p for p in badges if p.get("bbox")]
    sources = sorted({p.get("source_type") for p in badges})
    print(f"   {len(facts)} canonical facts, evidence sources {sources}, {len(with_bbox)} photo boxes")
    check("facts extracted from photos", any(p.get("source_type") == "photo" for p in badges))
    check("facts extracted from transcript", any(p.get("source_type") == "transcript" for p in badges))
    check("photo evidence carries bbox", bool(with_bbox))
    statuses: dict[str, int] = {}
    for block in view.get("blocks", []):
        for seg in block.get("segments", []):
            for item in seg.get("items", []):
                statuses[item.get("status", "?")] = statuses.get(item.get("status", "?"), 0) + 1
    print(f"   item status: {dict(sorted(statuses.items()))}")
    check("checklist has filled items", statuses.get("filled", 0) > 0)

    print("\n3. gaps and conflicts")
    codes = flag_codes(view)
    print(f"   flags: {sorted(c for c in codes if c)}")
    for f in codes.get("TRGS519-CORRUGATED", []):
        srcs = sorted({p.get("source_type") for p in f.get("provenance", [])})
        print(f"   asbestos flag evidence: {srcs}")
    asb = codes.get("TRGS519-CORRUGATED")
    check("asbestos flag", asb is not None)
    check("asbestos flag backed by a photo (not only the build-year prior)", has_photo_evidence(asb))
    check("old meter cabinet flag (wood/bakelite board)", "VDE4100-WOOD-BAKELITE" in codes)
    check("hot-water photo vs conversation conflict", any(c and "HOT-WATER" in c for c in codes))
    check("missing photo flagged (e.g. house connection box)", "MISSING-PHOTO" in codes)

    later = expected.get("later_photos") or {}
    if later:
        rev_before = view.get("visit_revision")
        n_before = len(view.get("canonical_facts", []))
        for name, slot in later.items():
            post_photo(base, vid, args.visit / "photos" / name, slot)
        after = get(base, f"/api/visits/{vid}/checklist-y")
        rev_after = after.get("visit_revision")
        changed = rev_after != rev_before or len(after.get("canonical_facts", [])) != n_before
        check(f"checklist updates after adding {', '.join(later)}", changed, f"revision {rev_before} -> {rev_after}")
        view = after

    export = get(base, f"/api/visits/{vid}/export/reonic")
    check("strict Reonic export", isinstance(export, dict) and bool(export), f"{len(json.dumps(export))} bytes")

    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed in {time.perf_counter() - t0:.0f}s "
          f"(visit {vid})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
