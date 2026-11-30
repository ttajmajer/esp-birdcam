"""Background photo processing queue: thumbnail, detection, species, visit summary."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import timedelta

from PIL import Image
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from . import storage
from .config import Settings
from .ml.base import Pipeline
from .models import ObservationVisitLink, Photo, Visit, now
from .services import species_label_map, summarize_visit

log = logging.getLogger("birdcam.worker")


class Worker:
    def __init__(self, engine: Engine, settings: Settings, pipeline: Pipeline) -> None:
        self.engine = engine
        self.settings = settings
        self.pipeline = pipeline
        self.queue: asyncio.Queue[int] = asyncio.Queue()
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        with Session(self.engine) as s:
            for pid in s.exec(select(Photo.id).where(Photo.processed == False)):  # noqa: E712
                self.queue.put_nowait(pid)
        self._task = asyncio.create_task(self._run(), name="birdcam-worker")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    def submit(self, photo_id: int) -> None:
        self.queue.put_nowait(photo_id)

    async def join(self) -> None:
        await self.queue.join()

    async def _run(self) -> None:
        while True:
            pid = await self.queue.get()
            try:
                await asyncio.to_thread(self.process, pid)
            except Exception:  # noqa: BLE001
                log.exception("failed to process photo %s", pid)
            finally:
                self.queue.task_done()

    def process(self, photo_id: int) -> None:
        st = self.settings
        with Session(self.engine) as s:
            photo = s.get(Photo, photo_id)
            if photo is None or photo.processed:
                return
            if photo.thumb_path is None:
                photo.thumb_path = storage.make_thumbnail(st.photos_dir, st.thumbs_dir, photo.path, st.thumb_size)

            with Image.open(st.photos_dir / photo.path) as img:
                result = self.pipeline.analyze(img)

            labels = species_label_map(s)
            photo.has_bird = result.has_bird
            photo.bird_score = result.bird_score
            photo.bird_count = len(result.detections) if result.has_bird else 0
            photo.boxes_json = json.dumps(
                [[round(c, 4) for c in d.box] + [round(d.score, 3)] for d in result.detections]
            ) if result.detections else None
            preds = [
                {"latin": p.label, "species_id": labels.get(p.label), "score": round(p.score, 4)}
                for p in result.predictions
            ]
            photo.predictions_json = json.dumps(preds) if preds else None
            top = next((p for p in preds if p["species_id"]), None)
            photo.species_id = top["species_id"] if top else None
            photo.species_score = top["score"] if top else None
            photo.processed = True
            s.add(photo)
            s.flush()

            visit = s.get(Visit, photo.visit_id)
            summarize_visit(s, visit, st.species_auto_threshold, self.pipeline.detector is not None)
            s.commit()


def purge_empty(engine: Engine, settings: Settings) -> int:
    """Delete bird-less photos older than empty_retention_days (files and rows)."""
    cutoff = now() - timedelta(days=settings.empty_retention_days)
    removed = 0
    with Session(engine) as s:
        old = s.exec(
            select(Photo).where(Photo.has_bird == False).where(Photo.taken_at < cutoff)  # noqa: E712
        ).all()
        visit_ids = set()
        for p in old:
            visit = s.get(Visit, p.visit_id)
            if visit and visit.status == "confirmed":
                continue  # the user marked the visit as a bird, keep all of it
            storage.delete_files(settings.photos_dir, settings.thumbs_dir, p.path, p.thumb_path)
            visit_ids.add(p.visit_id)
            s.delete(p)
            removed += 1
        s.flush()
        for vid in visit_ids:
            visit = s.get(Visit, vid)
            remaining = s.exec(select(Photo.id).where(Photo.visit_id == vid)).first()
            if visit and remaining is None:
                for link in s.exec(select(ObservationVisitLink).where(ObservationVisitLink.visit_id == vid)):
                    s.delete(link)
                s.delete(visit)
        s.commit()
    return removed


def reapply_threshold(engine: Engine, settings: Settings, has_detector: bool) -> int:
    """Re-filter already processed photos with the current bird_threshold, from the stored detections.

    Only drops detections (raising the threshold); a lower threshold needs the detector to run again.
    Confirmed and rejected visits keep their status. Returns the number of photos changed."""
    if not has_detector:
        return 0
    thr = settings.bird_threshold
    changed = 0
    with Session(engine) as s:
        photos = s.exec(select(Photo).where(Photo.processed == True).where(Photo.has_bird == True)).all()  # noqa: E712
        visit_ids = set()
        for p in photos:
            boxes = json.loads(p.boxes_json) if p.boxes_json else []
            kept = [b for b in boxes if b[4] >= thr]
            if len(kept) == len(boxes) and (p.bird_score or 0) >= thr:
                continue
            p.boxes_json = json.dumps(kept) if kept else None
            p.has_bird = bool(kept)
            p.bird_count = len(kept)
            s.add(p)
            visit_ids.add(p.visit_id)
            changed += 1
        s.flush()
        for vid in visit_ids:
            visit = s.get(Visit, vid)
            if visit:
                summarize_visit(s, visit, settings.species_auto_threshold, has_detector)
        s.commit()
    return changed
