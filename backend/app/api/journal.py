"""Observation journal and statistics."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, col, select

from ..db import get_session
from ..models import Observation, ObservationVisitLink, Species, Visit, now
from ..schemas import ObservationIn, ObservationOut, ObservationPatch
from ..services import draft_observations, visit_species_id
from .common import cover_photo, photo_out

router = APIRouter(prefix="/api")


def _obs_out(session: Session, o: Observation) -> ObservationOut:
    vids = list(
        session.exec(select(ObservationVisitLink.visit_id).where(ObservationVisitLink.observation_id == o.id))
    )
    cover = None
    for vid in vids:
        p = cover_photo(session, vid)
        if p and (cover is None or (p.species_score or 0) > (cover.species_score or 0)):
            cover = p
    return ObservationOut(**o.model_dump(), visit_ids=sorted(vids), cover=photo_out(cover) if cover else None)


def _check(session: Session, species_id: int | None, status: str | None) -> None:
    if species_id is not None and session.get(Species, species_id) is None:
        raise HTTPException(422, "unknown species")
    if status is not None and status not in ("draft", "approved"):
        raise HTTPException(422, "status: draft or approved")


@router.get("/observations", response_model=list[ObservationOut])
def list_observations(
    date_from: date | None = None,
    date_to: date | None = None,
    species_id: int | None = None,
    session: Session = Depends(get_session),
):
    q = select(Observation).order_by(col(Observation.day).desc(), col(Observation.id))
    if date_from:
        q = q.where(Observation.day >= date_from)
    if date_to:
        q = q.where(Observation.day <= date_to)
    if species_id:
        q = q.where(Observation.species_id == species_id)
    return [_obs_out(session, o) for o in session.exec(q)]


@router.post("/observations", response_model=ObservationOut, status_code=201)
def create_observation(body: ObservationIn, session: Session = Depends(get_session)):
    _check(session, body.species_id, body.status)
    o = Observation(**body.model_dump(exclude={"visit_ids"}))
    session.add(o)
    session.flush()
    for vid in set(body.visit_ids):
        if session.get(Visit, vid) is None:
            raise HTTPException(422, f"unknown visit {vid}")
        session.add(ObservationVisitLink(observation_id=o.id, visit_id=vid))
    session.commit()
    session.refresh(o)
    return _obs_out(session, o)


@router.post("/observations/draft", response_model=list[ObservationOut])
def make_drafts(day: date, session: Session = Depends(get_session)):
    """Create or update draft entries from the day's visits (confirmed or confident)."""
    return [_obs_out(session, o) for o in draft_observations(session, day)]


@router.patch("/observations/{obs_id}", response_model=ObservationOut)
def patch_observation(obs_id: int, body: ObservationPatch, session: Session = Depends(get_session)):
    o = session.get(Observation, obs_id)
    if o is None:
        raise HTTPException(404)
    _check(session, body.species_id, body.status)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(o, k, v)
    o.updated_at = now()
    session.add(o)
    session.commit()
    session.refresh(o)
    return _obs_out(session, o)


@router.delete("/observations/{obs_id}", status_code=204)
def delete_observation(obs_id: int, session: Session = Depends(get_session)):
    o = session.get(Observation, obs_id)
    if o is None:
        raise HTTPException(404)
    for link in session.exec(select(ObservationVisitLink).where(ObservationVisitLink.observation_id == obs_id)):
        session.delete(link)
    session.delete(o)
    session.commit()


@router.get("/stats")
def stats(days: int = 30, session: Session = Depends(get_session)):
    """Bird visits: daily by species, hourly distribution, species totals."""
    start = now() - timedelta(days=days)
    visits = session.exec(
        select(Visit)
        .where(Visit.started_at >= start)
        .where(col(Visit.status).in_(["auto", "confirmed", "needs_review"]))
    ).all()
    daily: dict[str, Counter] = defaultdict(Counter)
    hourly = [0] * 24
    totals: Counter = Counter()
    for v in visits:
        sid = visit_species_id(v)
        key = str(sid) if sid else "unknown"
        daily[v.started_at.date().isoformat()][key] += 1
        hourly[v.started_at.hour] += 1
        totals[key] += 1
    return {
        "days": days,
        "visits": len(visits),
        "daily": [{"day": d, "counts": dict(c)} for d, c in sorted(daily.items())],
        "hourly": hourly,
        "totals": [{"species": k, "visits": n} for k, n in totals.most_common()],
    }
