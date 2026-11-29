from __future__ import annotations

import logging
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlmodel import Session

from .. import storage
from ..db import get_session
from ..models import Photo, now
from ..schemas import IngestOut
from ..services import assign_visit, device_by_token

router = APIRouter()
log = logging.getLogger("birdcam.ingest")


def _capture_time(ts: float | None) -> datetime:
    """Capture time from the ESP (NTP) if it looks sane; otherwise the server time."""
    current = now()
    if ts is None or ts < 1_600_000_000:
        return current
    taken = datetime.fromtimestamp(ts).replace(microsecond=0)
    if taken > current + timedelta(minutes=5) or taken < current - timedelta(days=7):
        return current
    return taken


@router.post("/api/ingest", response_model=IngestOut, status_code=201)
async def ingest(
    request: Request,
    session: Session = Depends(get_session),
    x_device_token: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
    x_event_id: str | None = Header(default=None),
    x_seq: int | None = Header(default=None),
    x_motion_score: float | None = Header(default=None),
    x_capture_time: float | None = Header(default=None),
    content_length: int | None = Header(default=None),
) -> IngestOut:
    """Accept a raw JPEG (Content-Type: image/jpeg) from the ESP32-CAM or the simulator."""
    token = x_device_token
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    device = device_by_token(session, token) if token else None
    if device is None:
        raise HTTPException(401, "unknown device token")

    st = request.app.state.settings
    if content_length and content_length > st.max_upload_bytes:
        raise HTTPException(413, "photo too large")
    data = await request.body()
    if len(data) > st.max_upload_bytes:
        raise HTTPException(413, "photo too large")
    try:
        width, height = storage.validate_jpeg(data)
    except storage.InvalidImage as exc:
        raise HTTPException(400, str(exc)) from exc

    taken_at = _capture_time(x_capture_time)
    visit = assign_visit(session, device.id, taken_at, st.visit_gap_s)
    rel = storage.save_photo(st.photos_dir, data, taken_at)
    photo = Photo(
        visit_id=visit.id,
        device_id=device.id,
        taken_at=taken_at,
        event_id=x_event_id,
        seq=x_seq,
        motion_score=x_motion_score,
        path=rel,
        width=width,
        height=height,
    )
    session.add(photo)
    device.last_seen = now()
    device.last_ip = request.client.host if request.client else None
    session.add(device)
    session.commit()
    session.refresh(photo)
    request.app.state.worker.submit(photo.id)
    log.info("photo %s from %s (visit %s, motion %s)", photo.id, device.name, visit.id, x_motion_score)
    return IngestOut(photo_id=photo.id, visit_id=visit.id)
