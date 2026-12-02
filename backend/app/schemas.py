from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel


class SpeciesOut(BaseModel):
    id: int
    latin: str
    names: dict[str, str]  # common names by language code


class PredictionOut(BaseModel):
    latin: str
    species_id: int | None
    score: float


class PhotoOut(BaseModel):
    id: int
    visit_id: int
    taken_at: datetime
    url: str
    thumb_url: str | None
    width: int | None
    height: int | None
    motion_score: float | None
    processed: bool
    has_bird: bool | None
    bird_score: float | None
    bird_count: int
    boxes: list[list[float]] | None
    predictions: list[PredictionOut] | None
    species_id: int | None
    species_score: float | None


class VisitOut(BaseModel):
    id: int
    device_id: int
    started_at: datetime
    ended_at: datetime
    photo_count: int
    bird_photo_count: int
    max_birds: int
    suggested_species_id: int | None
    suggested_confidence: float | None
    confirmed_species_id: int | None
    status: str
    note: str | None
    cover: PhotoOut | None = None


class VisitDetail(VisitOut):
    photos: list[PhotoOut]


class VisitBulk(BaseModel):
    ids: list[int]
    # rejected | confirmed (with the suggested species) | needs_review (undo)
    status: str


class VisitPatch(BaseModel):
    # confirm the species (status=confirmed) or reject the visit (status=rejected: not a bird / unwanted)
    status: str | None = None
    confirmed_species_id: int | None = None
    note: str | None = None


class ObservationIn(BaseModel):
    day: date
    species_id: int
    count: int = 1
    note: str | None = None
    status: str = "draft"
    visit_ids: list[int] = []


class ObservationPatch(BaseModel):
    species_id: int | None = None
    count: int | None = None
    note: str | None = None
    status: str | None = None


class ObservationOut(BaseModel):
    id: int
    day: date
    species_id: int
    count: int
    note: str | None
    status: str
    created_at: datetime
    updated_at: datetime
    visit_ids: list[int]
    cover: PhotoOut | None = None


class IngestOut(BaseModel):
    photo_id: int
    visit_id: int


class DeviceOut(BaseModel):
    id: int
    name: str
    last_seen: datetime | None
    last_ip: str | None
