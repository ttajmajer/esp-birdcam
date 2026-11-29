from __future__ import annotations

from sqlmodel import Session, col, select

from ..models import Photo, Visit
from ..schemas import PhotoOut, VisitOut
from ..services import parse_json


def photo_out(p: Photo) -> PhotoOut:
    return PhotoOut(
        id=p.id,
        visit_id=p.visit_id,
        taken_at=p.taken_at,
        url=f"/media/photos/{p.path}",
        thumb_url=f"/media/thumbs/{p.thumb_path}" if p.thumb_path else None,
        width=p.width,
        height=p.height,
        motion_score=p.motion_score,
        processed=p.processed,
        has_bird=p.has_bird,
        bird_score=p.bird_score,
        bird_count=p.bird_count,
        boxes=parse_json(p.boxes_json),
        predictions=parse_json(p.predictions_json),
        species_id=p.species_id,
        species_score=p.species_score,
    )


def cover_photo(session: Session, visit_id: int) -> Photo | None:
    """Best photo of a visit: most confident species, then most confident bird, then the first one."""
    photos = session.exec(select(Photo).where(Photo.visit_id == visit_id).order_by(col(Photo.taken_at))).all()
    if not photos:
        return None
    return max(photos, key=lambda p: (bool(p.has_bird), p.species_score or 0, p.bird_score or 0))


def visit_out(session: Session, v: Visit) -> VisitOut:
    cover = cover_photo(session, v.id)
    return VisitOut(**v.model_dump(), cover=photo_out(cover) if cover else None)
