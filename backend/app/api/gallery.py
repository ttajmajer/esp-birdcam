"""Photos, visits and species."""

from __future__ import annotations

import json
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlmodel import Session, col, or_, select

from ..db import get_session
from ..models import Photo, Species, Visit
from ..schemas import PhotoOut, SpeciesOut, VisitBulk, VisitDetail, VisitOut, VisitPatch
from ..services import DELETABLE_STATUSES, day_bounds, delete_visit
from .common import photo_out, visit_out

router = APIRouter(prefix="/api")

VISIT_STATUSES = {"processing", "empty", "needs_review", "auto", "confirmed", "rejected"}


@router.get("/species", response_model=list[SpeciesOut])
def list_species(session: Session = Depends(get_session)):
    return [
        SpeciesOut(id=sp.id, latin=sp.latin, names=json.loads(sp.names or "{}"))
        for sp in session.exec(select(Species).order_by(Species.latin))
    ]


@router.get("/days")
def list_days(hide_empty: bool = True, session: Session = Depends(get_session)):
    """Days with photos: visit and photo counts (for gallery navigation)."""
    day = func.date(Visit.started_at)
    q = select(day, func.count(Visit.id), func.sum(Visit.photo_count)).group_by(day).order_by(day.desc())
    if hide_empty:
        q = q.where(col(Visit.status).not_in(["empty", "rejected"]))
    return [{"day": d, "visits": n, "photos": int(p or 0)} for d, n, p in session.exec(q)]


@router.get("/photos", response_model=list[PhotoOut])
def list_photos(
    day: date | None = None,
    species_id: int | None = None,
    visit_id: int | None = None,
    hide_empty: bool = True,
    limit: int = 200,
    offset: int = 0,
    session: Session = Depends(get_session),
):
    q = select(Photo).order_by(col(Photo.taken_at).desc())
    if day:
        start, end = day_bounds(day)
        q = q.where(Photo.taken_at >= start).where(Photo.taken_at < end)
    if visit_id:
        q = q.where(Photo.visit_id == visit_id)
    if species_id:
        q = q.join(Visit).where(
            or_(
                Visit.confirmed_species_id == species_id,
                (Visit.confirmed_species_id == None) & (Photo.species_id == species_id),  # noqa: E711
            )
        )
    if hide_empty:
        q = q.where(or_(Photo.has_bird == None, Photo.has_bird == True))  # noqa: E711,E712
    return [photo_out(p) for p in session.exec(q.offset(offset).limit(min(limit, 1000)))]


@router.get("/visits", response_model=list[VisitOut])
def list_visits(
    day: date | None = None,
    status: str | None = None,
    species_id: int | None = None,
    hide_empty: bool = True,
    limit: int = 100,
    offset: int = 0,
    session: Session = Depends(get_session),
):
    q = select(Visit).order_by(col(Visit.started_at).desc())
    if day:
        start, end = day_bounds(day)
        q = q.where(Visit.started_at >= start).where(Visit.started_at < end)
    if status:
        q = q.where(col(Visit.status).in_(status.split(",")))
    elif hide_empty:
        q = q.where(col(Visit.status).not_in(["empty", "rejected"]))
    if species_id:
        q = q.where(
            or_(
                Visit.confirmed_species_id == species_id,
                (Visit.confirmed_species_id == None) & (Visit.suggested_species_id == species_id),  # noqa: E711
            )
        )
    return [visit_out(session, v) for v in session.exec(q.offset(offset).limit(min(limit, 500)))]


@router.get("/visits/{visit_id}", response_model=VisitDetail)
def get_visit(visit_id: int, session: Session = Depends(get_session)):
    v = session.get(Visit, visit_id)
    if v is None:
        raise HTTPException(404)
    photos = session.exec(select(Photo).where(Photo.visit_id == visit_id).order_by(col(Photo.taken_at))).all()
    base = visit_out(session, v)
    return VisitDetail(**base.model_dump(), photos=[photo_out(p) for p in photos])


@router.patch("/visits/{visit_id}", response_model=VisitOut)
def patch_visit(visit_id: int, body: VisitPatch, session: Session = Depends(get_session)):
    v = session.get(Visit, visit_id)
    if v is None:
        raise HTTPException(404)
    if body.confirmed_species_id is not None:
        if session.get(Species, body.confirmed_species_id) is None:
            raise HTTPException(422, "unknown species")
        v.confirmed_species_id = body.confirmed_species_id
        v.status = "confirmed"
    if body.status is not None:
        if body.status not in VISIT_STATUSES:
            raise HTTPException(422, "unknown status")
        if body.status == "confirmed" and not (v.confirmed_species_id or v.suggested_species_id):
            raise HTTPException(422, "no species to confirm")
        if body.status == "confirmed" and v.confirmed_species_id is None:
            v.confirmed_species_id = v.suggested_species_id
        v.status = body.status
    if body.note is not None:
        v.note = body.note
    session.add(v)
    session.commit()
    session.refresh(v)
    return visit_out(session, v)


BULK_STATUSES = {"rejected", "confirmed", "needs_review"}


@router.post("/visits/bulk")
def bulk_visits(body: VisitBulk, session: Session = Depends(get_session)):
    """Set the status of many visits at once. Confirming uses each visit's suggested species and skips
    visits without one."""
    if body.status not in BULK_STATUSES:
        raise HTTPException(422, "allowed statuses: " + ", ".join(sorted(BULK_STATUSES)))
    if len(body.ids) > 1000:
        raise HTTPException(422, "at most 1000 visits at once")
    updated = skipped = 0
    for v in session.exec(select(Visit).where(col(Visit.id).in_(body.ids))).all():
        if body.status == "confirmed":
            species = v.confirmed_species_id or v.suggested_species_id
            if species is None:
                skipped += 1
                continue
            v.confirmed_species_id = species
        v.status = body.status
        session.add(v)
        updated += 1
    session.commit()
    return {"updated": updated, "skipped": skipped}


@router.delete("/visits/{visit_id}", status_code=204)
def remove_visit(visit_id: int, request: Request, session: Session = Depends(get_session)):
    """Delete an empty or rejected visit together with its photos."""
    v = session.get(Visit, visit_id)
    if v is None:
        raise HTTPException(404)
    if v.status not in DELETABLE_STATUSES:
        raise HTTPException(409, "only empty or rejected visits can be deleted")
    st = request.app.state.settings
    delete_visit(session, v, st.photos_dir, st.thumbs_dir)
    session.commit()


@router.post("/visits/purge")
def purge_visits(
    request: Request,
    status: str = "rejected",
    day: date | None = None,
    session: Session = Depends(get_session),
):
    """Delete all visits with the given statuses (empty/rejected only), optionally from a single day."""
    statuses = {s for s in status.split(",") if s}
    if not statuses or not statuses <= DELETABLE_STATUSES:
        raise HTTPException(422, "allowed statuses: empty, rejected")
    q = select(Visit).where(col(Visit.status).in_(statuses))
    if day:
        start, end = day_bounds(day)
        q = q.where(Visit.started_at >= start).where(Visit.started_at < end)
    st = request.app.state.settings
    visits = photos = 0
    for v in session.exec(q).all():
        photos += delete_visit(session, v, st.photos_dir, st.thumbs_dir)
        visits += 1
    session.commit()
    return {"visits": visits, "photos": photos}
