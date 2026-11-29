"""Data model. Times are stored as the server's local time (naive datetime).

This is a home app running in a single time zone, and the journal groups observations
by local day, so this keeps the queries simple.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel


def now() -> datetime:
    return datetime.now().replace(microsecond=0)


class Device(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(unique=True, index=True)
    token_hash: str
    created_at: NaiveDatetime = Field(default_factory=now)
    last_seen: NaiveDatetime | None = None
    last_ip: str | None = None


class Species(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    latin: str = Field(unique=True, index=True)
    # common names by language as JSON, e.g. {"en": "Great tit", "pl": "bogatka"}
    names: str = "{}"
    # comma-separated Latin synonyms (model taxonomies are often older)
    aliases: str = ""
    feeder: bool = True


class Visit(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    device_id: int = Field(foreign_key="device.id", index=True)
    started_at: NaiveDatetime = Field(index=True)
    ended_at: NaiveDatetime
    photo_count: int = 0
    bird_photo_count: int = 0
    max_birds: int = 0
    suggested_species_id: int | None = Field(default=None, foreign_key="species.id")
    suggested_confidence: float | None = None
    confirmed_species_id: int | None = Field(default=None, foreign_key="species.id")
    # processing | empty | needs_review | auto | confirmed | rejected
    status: str = Field(default="processing", index=True)
    note: str | None = None


class Photo(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    visit_id: int = Field(foreign_key="visit.id", index=True)
    device_id: int = Field(foreign_key="device.id")
    taken_at: NaiveDatetime = Field(index=True)
    received_at: NaiveDatetime = Field(default_factory=now)
    event_id: str | None = None
    seq: int | None = None
    motion_score: float | None = None
    path: str  # relative to data_dir/photos
    thumb_path: str | None = None  # relative to data_dir/thumbs
    width: int | None = None
    height: int | None = None
    processed: bool = Field(default=False, index=True)
    has_bird: bool | None = None
    bird_score: float | None = None
    bird_count: int = 0
    boxes_json: str | None = None  # [[x0,y0,x1,y1,score], ...] normalized
    predictions_json: str | None = None  # [{"latin","species_id","score"}, ...]
    species_id: int | None = Field(default=None, foreign_key="species.id")
    species_score: float | None = None


class ObservationVisitLink(SQLModel, table=True):
    observation_id: int = Field(foreign_key="observation.id", primary_key=True)
    visit_id: int = Field(foreign_key="visit.id", primary_key=True)


class Observation(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    day: date = Field(index=True)
    species_id: int = Field(foreign_key="species.id")
    count: int = 1
    note: str | None = None
    # draft | approved
    status: str = "draft"
    created_at: NaiveDatetime = Field(default_factory=now)
    updated_at: NaiveDatetime = Field(default_factory=now)
