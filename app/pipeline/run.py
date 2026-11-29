"""Single entry point for the AI layer: one call per visit, Reonic-shaped result out.

Steps stay separate functions; a failing step is recorded in progress and the run continues
with what it has.
"""

import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from pydantic import BaseModel, Field

from app.clients.gemini import generate_json
from app.forms import load_reonic_map
from app.models import (
    Fact,
    Flag,
    FollowUp,
    Item,
    PhotoInfo,
    Progress,
    Result,
    SyncAnswer,
)
from app.pipeline.answers import answers_to_facts
from app.pipeline.crosscheck import crosscheck
from app.pipeline.fill import fill
from app.pipeline.gaps import gaps
from app.pipeline.transcript import extract_transcript
from app.pipeline.validate import Disagreement, validate_photo
from app.reonic import _checklist_ids, to_reonic

log = logging.getLogger("run")

PHOTO_WORKERS = 4


@dataclass
class PhotoIn:
    filename: str
    data: bytes
    slot_id: str | None = None


class VisitRun(BaseModel):
    result: Result
    internal: dict[str, Item] = Field(default_factory=dict)
    disagreements: list[Disagreement] = Field(default_factory=list)
    followups: list[FollowUp] = Field(default_factory=list)  # for the phone, ranked


def _failed(step: str, exc: Exception) -> str:
    # type only: exception messages may echo transcript or photo content
    log.error("step=%s failed: %s", step, type(exc).__name__)
    return "error"


def _refs(spec: dict) -> set[str]:
    refs = {f"photo.{s}" for s in spec.get("slots", [])}
    refs.update(spec.get("parts", {}))
    if spec.get("key"):
        refs.add(spec["key"])
    return refs


def _rewrite_flags(flags: list[Flag], reonic_ids: set[str]) -> list[Flag]:
    specs = [(i, _refs(s)) for i, s in load_reonic_map()["items"].items() if i in reonic_ids]
    out = []
    for f in flags:
        new = next((i for i, refs in specs if f.item_id in refs), None) if f.item_id else None
        out.append(f.model_copy(update={"item_id": new}) if new else f)
    return out


def run_visit(
    photos: list[PhotoIn],
    transcript: dict | None,
    answers: list[SyncAnswer],
    drafts: list[Fact],
    checklist: dict | None = None,
    *,
    call: Callable[..., dict] = generate_json,
) -> VisitRun:
    progress = Progress()
    infos: dict[str, PhotoInfo] = {}
    cloud: list[Fact] = []
    disagreements: list[Disagreement] = []

    total = len(photos)

    def triage(n: int, p: PhotoIn):
        t0 = time.monotonic()
        v = validate_photo(p.data, p.filename, p.slot_id, drafts, call=call)
        log.info("triage photo %d/%d done in %.1fs", n, total, time.monotonic() - t0)
        return v

    def facts_step():
        t0 = time.monotonic()
        out = extract_transcript(transcript, call=call).facts
        log.info("facts done in %.1fs", time.monotonic() - t0)
        return out

    progress.triage = "done"
    progress.facts = "done"
    spoken: list[Fact] = []
    with ThreadPoolExecutor(max_workers=PHOTO_WORKERS + 1) as pool:
        # transcript gets its own thread so the photo pool keeps PHOTO_WORKERS slots
        facts_future = pool.submit(facts_step) if transcript is not None else None
        with ThreadPoolExecutor(max_workers=PHOTO_WORKERS) as photo_pool:
            futures = [photo_pool.submit(triage, n, p) for n, p in enumerate(photos, 1)]
            # collect in input order so output is deterministic
            for p, fut in zip(photos, futures, strict=True):
                try:
                    v = fut.result()
                except Exception as exc:  # noqa: BLE001 - boundary: one bad photo must not stop the visit
                    progress.triage = _failed("triage", exc)
                    continue
                infos[p.filename] = v.photo
                cloud.extend(v.facts)
                disagreements.extend(v.disagreements)
        if facts_future is not None:
            try:
                spoken = facts_future.result()
            except Exception as exc:  # noqa: BLE001 - boundary: model/transcript failure is recorded, run continues
                progress.facts = _failed("facts", exc)
    try:
        given = answers_to_facts(answers)
    except Exception as exc:  # noqa: BLE001 - boundary: bad answers are recorded, run continues
        progress.facts = _failed("facts", exc)
        given = []

    facts = [*drafts, *cloud, *spoken, *given]
    internal: dict[str, Item] = {}
    all_facts = facts
    flags: list[Flag] = []
    try:
        internal, all_facts = fill(facts, infos)
        progress.fill = "done"
    except Exception as exc:  # noqa: BLE001 - boundary: recorded, run continues with empty items
        progress.fill = _failed("fill", exc)
    if progress.fill == "done":
        try:
            flags = crosscheck(internal)
            progress.crosscheck = "done"
        except Exception as exc:  # noqa: BLE001 - boundary: recorded, run continues without flags
            progress.crosscheck = _failed("crosscheck", exc)

    followups: list[FollowUp] = []
    if progress.crosscheck == "done":
        try:
            # internal item ids: gaps maps them to form slots, so run it before the Reonic rewrite
            followups = gaps(internal, flags)
        except Exception as exc:  # noqa: BLE001 - boundary: no follow-ups beats no result
            _failed("gaps", exc)

    items = internal
    if checklist is not None:
        try:
            items = to_reonic(internal, checklist)
            flags = _rewrite_flags(flags, _checklist_ids(checklist, set()))
        except Exception as exc:  # noqa: BLE001 - boundary: fall back to internal keys
            _failed("to_reonic", exc)

    result = Result(items=items, photos=infos, flags=flags, progress=progress, facts=all_facts)
    return VisitRun(result=result, internal=internal, disagreements=disagreements, followups=followups)
