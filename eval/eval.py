"""Measure the AI layer on test visits (eval/visits/<id>/expected.json).

Usage: uv run python eval/eval.py [--visit ID] [--fast] [--out eval/results]
Output carries keys, statuses and numbers only, never transcript text or quotes.
"""

import argparse
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VISITS = Path(__file__).resolve().parent / "visits"
NO_CACHE = "no cache entry"


class CacheMiss(Exception):
    pass


def _wrap(call, stats: dict):
    def wrapped(*a, **kw):
        try:
            return call(*a, **kw)
        except RuntimeError as exc:
            if NO_CACHE in str(exc):
                stats["misses"] += 1
            raise

    return wrapped


def _known(entry_list: list[str], check_id: str, needle: str) -> bool:
    for entry in entry_list:
        e = entry.lower()
        if check_id.startswith("item:") and e.split(":")[0].split()[0] == needle.lower():
            return True
        if check_id.startswith("flag:") and needle.lower() in e:
            return True
    return False


def expected_after_later(expected: dict) -> dict:
    """Expectations for the second pass: the later photos are now in, so their slots are filled."""
    later = set(expected.get("later_photos", {}).values())
    out = dict(expected)
    out["items"] = {**expected.get("items", {}), **{f"photo.{s}": {"status": "filled"} for s in later}}
    out["flags"] = [f for f in expected.get("flags", []) if not any(s in f["contains"] for s in later)]
    out["followups_include"] = [s for s in expected.get("followups_include", []) if s not in later]
    return out


def _shown(key: str, status: str, value) -> str:
    """Status, plus the value only for non-text keys (text keys can hold customer speech)."""
    from app.forms import load_fact_keys

    spec = load_fact_keys()["keys"].get(key)
    if spec and spec["type"] in ("enum", "bool", "list", "number") and value is not None:
        return f"{status}={json.dumps(value)}"
    return status


def score(expected: dict, run, latency: float) -> dict:
    from app.vocab import same_value

    internal = run.internal
    known = expected.get("known_failures", [])
    checks: list[dict] = []  # {id, ok, known, detail}

    def add(cid: str, ok: bool, needle: str, detail: str = ""):
        checks.append({"id": cid, "ok": ok, "known": _known(known, cid, needle), "detail": detail})

    status_hits = status_n = value_hits = value_n = 0
    for key, exp in expected.get("items", {}).items():
        got = internal.get(key)
        got_status = got.status if got else "missing"
        ok = got_status == exp["status"]
        status_n += 1
        status_hits += ok
        want = _shown(key, exp["status"], exp.get("value"))
        have = _shown(key, got_status, got.value if got else None)
        add(f"item:{key}", ok, key, f"{key}: expected {want} got {have}")
        if exp.get("value") is not None and got_status == "filled":
            vok = same_value(got.value, exp["value"])
            value_n += 1
            value_hits += vok
            add(f"item:{key}#value", vok, key, f"{key}: expected {want} got {have}")

    filled = [i for i in internal.values() if i.status == "filled"]
    with_fact = [i for i in filled if i.evidence and any(e.fact_id for e in i.evidence)]
    flags = run.result.flags
    exp_flags = expected.get("flags", [])
    matched: set[int] = set()
    flag_hits = 0
    for ef in exp_flags:
        idx = next(
            (n for n, f in enumerate(flags)
             if f.level == ef["level"] and ef["contains"].lower() in f.text.lower()),
            None,
        )
        ok = idx is not None
        if ok:
            matched.add(idx)
        flag_hits += ok
        add(f"flag:{ef['contains']}", ok, ef["contains"], f"flag {ef['level']} '{ef['contains']}': not raised")
    unexpected = [f.text for n, f in enumerate(flags) if f.level == "high" and n not in matched]
    unexpected_high = len(unexpected)

    fu_exp = expected.get("followups_include", [])
    fu_slots = {f.slot_id for f in run.followups}
    fu_hits = sum(1 for s in fu_exp if s in fu_slots)

    def ratio(a, b):
        return a / b if b else None

    return {
        "status_acc": ratio(status_hits, status_n),
        "value_acc": ratio(value_hits, value_n),
        "evidence_rate": ratio(len(with_fact), len(filled)),
        "flag_recall": ratio(flag_hits, len(exp_flags)),
        "unexpected_high": unexpected_high,
        "followup_hit": ratio(fu_hits, len(fu_exp)),
        "latency_s": round(latency, 2),
        "facts": len(run.result.facts),
        "steps": run.result.progress.model_dump(),
        "fixed": [c["id"] for c in checks if c["ok"] and c["known"]],
        "known_failing": [c["id"] for c in checks if not c["ok"] and c["known"]],
        "failed": [c["id"] for c in checks if not c["ok"] and not c["known"]],
        "failed_detail": [c["detail"] for c in checks if not c["ok"] and not c["known"]],
        "unexpected_high_texts": unexpected,
    }


def _load_photos(folder: Path, mapping: dict):
    from app.pipeline.run import PhotoIn

    return [PhotoIn(name, (folder / "photos" / name).read_bytes(), slot) for name, slot in mapping.items()]


def eval_visit(folder: Path, *, call=None) -> list[dict]:
    """Run one visit (plus the later_photos pass); returns one result dict per run."""
    from app.pipeline.run import run_visit

    if call is None:
        from app.clients.gemini import generate_json as call
    expected = json.loads((folder / "expected.json").read_text())
    tpath = folder / "transcript.json"
    transcript = json.loads(tpath.read_text()) if tpath.exists() else None
    passes = [(folder.name, dict(expected["photos"]))]
    if expected.get("later_photos"):
        passes.append((f"{folder.name}+later", {**expected["photos"], **expected["later_photos"]}))
    out = []
    for name, mapping in passes:
        stats = {"misses": 0}
        t0 = time.monotonic()
        run = run_visit(_load_photos(folder, mapping), transcript, [], [], checklist=None,
                        call=_wrap(call, stats))
        res = score(expected_after_later(expected) if name.endswith("+later") else expected, run,
                    time.monotonic() - t0)
        res["visit"] = name
        res["no_cache"] = stats["misses"] > 0
        out.append(res)
    return out


def _fmt(v) -> str:
    return "-" if v is None else f"{v:.2f}"


def print_table(rows: list[dict]) -> None:
    head = f"{'visit':26} {'status':>6} {'value':>6} {'evid':>6} {'flags':>6} {'hi+':>4} {'fup':>5} {'sec':>6} {'facts':>5}"
    print(head)
    print("-" * len(head))
    for r in rows:
        if r.get("error"):
            print(f"{r['visit']:26} {r['error']}")
            continue
        tag = "  [no cache]" if r.get("no_cache") else ""
        print(f"{r['visit']:26} {_fmt(r['status_acc']):>6} {_fmt(r['value_acc']):>6} {_fmt(r['evidence_rate']):>6} "
              f"{_fmt(r['flag_recall']):>6} {r['unexpected_high']:>4} {_fmt(r['followup_hit']):>5} "
              f"{r['latency_s']:>6} {r['facts']:>5}{tag}")
        for label, key in (("FAILED", "failed"), ("known failure", "known_failing"), ("fixed", "fixed")):
            if r[key]:
                print(f"    {label}: {', '.join(r[key])}")
        for line in r.get("failed_detail", []):
            print(f"      {line}")
        for text in r.get("unexpected_high_texts", []):
            print(f"      unexpected high flag: {text}")


def total(rows: list[dict]) -> dict:
    ok = [r for r in rows if not r.get("error") and not r.get("no_cache")]
    t = {"runs": len(rows), "scored": len(ok)}
    for k in ("status_acc", "value_acc", "evidence_rate", "flag_recall", "followup_hit"):
        vals = [r[k] for r in ok if r[k] is not None]
        t[k] = sum(vals) / len(vals) if vals else None
    t["unexpected_high"] = sum(r["unexpected_high"] for r in ok)
    return t


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--visit")
    ap.add_argument("--fast", action="store_true", help="cache only (MOCK_GEMINI=1)")
    ap.add_argument("--out", default=str(VISITS.parent / "results"))
    args = ap.parse_args(argv)
    if args.fast:
        os.environ["MOCK_GEMINI"] = "1"  # must precede the client import
    sys.path.insert(0, str(ROOT))

    folders = sorted(p for p in VISITS.iterdir() if (p / "expected.json").exists()) if VISITS.exists() else []
    if args.visit:
        folders = [p for p in folders if p.name == args.visit]
    if not folders:
        print("no visits with expected.json found")
        return 0
    rows: list[dict] = []
    for f in folders:
        print(f"running {f.name} ...", flush=True)
        try:
            rows.extend(eval_visit(f))
        except Exception as exc:  # noqa: BLE001 - one broken visit must not hide the others
            rows.append({"visit": f.name, "error": f"error: {type(exc).__name__}"})
    print_table(rows)
    tot = total(rows)
    print("-" * 20)
    print("TOTAL " + " ".join(f"{k}={_fmt(v) if isinstance(v, float) else v}" for k, v in tot.items()))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    (out / f"{stamp}.json").write_text(json.dumps({"total": tot, "runs": rows}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
