"""Domain logic: devices, grouping photos into visits, visit summary, journal."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from collections import defaultdict
from datetime import date, datetime, timedelta

from pathlib import Path

from sqlmodel import Session, col, select

from . import storage
from .models import Device, Observation, ObservationVisitLink, Photo, Species, Visit, now

# --- devices ----------------------------------------------------------------


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_device(session: Session, name: str) -> tuple[Device, str]:
    token = secrets.token_urlsafe(24)
    dev = Device(name=name, token_hash=hash_token(token))
    session.add(dev)
    session.commit()
    session.refresh(dev)
    return dev, token


def rotate_token(session: Session, dev: Device) -> str:
    token = secrets.token_urlsafe(24)
    dev.token_hash = hash_token(token)
    session.add(dev)
    session.commit()
    return token


def device_by_token(session: Session, token: str) -> Device | None:
    h = hash_token(token)
    for dev in session.exec(select(Device)):
        if hmac.compare_digest(dev.token_hash, h):
            return dev
    return None


# --- species ----------------------------------------------------------------


def species_label_map(session: Session) -> dict[str, int]:
    """Latin name or synonym -> species.id."""
    out: dict[str, int] = {}
    for sp in session.exec(select(Species)):
        out[sp.latin] = sp.id
        for alias in filter(None, (a.strip() for a in sp.aliases.split(","))):
            out[alias] = sp.id
    return out


# --- visits -----------------------------------------------------------------


def assign_visit(session: Session, device_id: int, taken_at: datetime, gap_s: int) -> Visit:
    """A photo joins the visit whose time range (± gap) covers it; otherwise a new visit starts.

    Also works for photos that arrive late (retries on the ESP).
    """
    gap = timedelta(seconds=gap_s)
    visit = session.exec(
        select(Visit)
        .where(Visit.device_id == device_id)
        .where(Visit.started_at <= taken_at + gap)
        .where(Visit.ended_at >= taken_at - gap)
        .order_by(col(Visit.ended_at).desc())
    ).first()
    if visit is None:
        visit = Visit(device_id=device_id, started_at=taken_at, ended_at=taken_at)
    else:
        visit.started_at = min(visit.started_at, taken_at)
        visit.ended_at = max(visit.ended_at, taken_at)
        if visit.status not in ("confirmed", "rejected"):
            visit.status = "processing"
    session.add(visit)
    session.flush()
    return visit


def summarize_visit(session: Session, visit: Visit, auto_threshold: float, has_detector: bool) -> Visit:
    photos = session.exec(select(Photo).where(Photo.visit_id == visit.id)).all()
    visit.photo_count = len(photos)
    birds = [p for p in photos if p.has_bird]
    visit.bird_photo_count = len(birds)
    visit.max_birds = max((p.bird_count for p in photos), default=0)

    # voting: sum of species confidence over the photos that predicted it
    votes: dict[int, float] = defaultdict(float)
    voters = 0
    for p in photos:
        if p.has_bird is False or p.species_id is None:
            continue
        votes[p.species_id] += p.species_score or 0.0
        voters += 1
    if votes:
        best = max(votes, key=votes.__getitem__)
        visit.suggested_species_id = best
        visit.suggested_confidence = round(votes[best] / voters, 3)
    else:
        visit.suggested_species_id = None
        visit.suggested_confidence = None

    if visit.status not in ("confirmed", "rejected"):
        if any(not p.processed for p in photos):
            visit.status = "processing"
        elif has_detector and not birds:
            visit.status = "empty"
        elif visit.suggested_species_id and (visit.suggested_confidence or 0) >= auto_threshold:
            visit.status = "auto"
        else:
            visit.status = "needs_review"
    session.add(visit)
    return visit


def visit_species_id(visit: Visit) -> int | None:
    if visit.status == "confirmed":
        return visit.confirmed_species_id
    if visit.status == "auto":
        return visit.suggested_species_id
    return None


# --- journal ----------------------------------------------------------------


def day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, datetime.min.time())
    return start, start + timedelta(days=1)


def draft_observations(session: Session, day: date) -> list[Observation]:
    """Draft journal entries from the confirmed and confident visits of a day.

    A species that already has an entry gets the new visit links; the bird count is raised
    only in drafts (approved entries are left untouched).
    """
    start, end = day_bounds(day)
    visits = session.exec(
        select(Visit).where(Visit.started_at >= start).where(Visit.started_at < end)
    ).all()
    by_species: dict[int, list[Visit]] = defaultdict(list)
    for v in visits:
        sid = visit_species_id(v)
        if sid:
            by_species[sid].append(v)

    touched: list[Observation] = []
    for sid, vs in by_species.items():
        obs = session.exec(
            select(Observation).where(Observation.day == day).where(Observation.species_id == sid)
        ).first()
        count = max(max(v.max_birds for v in vs), 1)
        if obs is None:
            obs = Observation(day=day, species_id=sid, count=count)
            session.add(obs)
            session.flush()
        elif obs.status == "draft" and count > obs.count:
            obs.count = count
            obs.updated_at = now()
        linked = set(
            session.exec(
                select(ObservationVisitLink.visit_id).where(ObservationVisitLink.observation_id == obs.id)
            )
        )
        for v in vs:
            if v.id not in linked:
                session.add(ObservationVisitLink(observation_id=obs.id, visit_id=v.id))
        touched.append(obs)
    session.commit()
    return touched


# --- deletion ---------------------------------------------------------------

DELETABLE_STATUSES = {"empty", "rejected"}


def delete_visit(session: Session, visit: Visit, photos_dir: Path, thumbs_dir: Path) -> int:
    """Delete a visit with its photos (files and rows) and journal links. Returns the photo count.
    Does not commit."""
    photos = session.exec(select(Photo).where(Photo.visit_id == visit.id)).all()
    for p in photos:
        storage.delete_files(photos_dir, thumbs_dir, p.path, p.thumb_path)
        session.delete(p)
    for link in session.exec(select(ObservationVisitLink).where(ObservationVisitLink.visit_id == visit.id)):
        session.delete(link)
    session.flush()
    session.delete(visit)
    return len(photos)


def parse_json(value: str | None):
    return json.loads(value) if value else None
