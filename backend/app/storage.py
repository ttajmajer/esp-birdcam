"""Storing photos and thumbnails on disk."""

from __future__ import annotations

import io
import uuid
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps


class InvalidImage(ValueError):
    pass


def validate_jpeg(data: bytes) -> tuple[int, int]:
    if not data.startswith(b"\xff\xd8"):
        raise InvalidImage("not a JPEG")
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            return img.size
    except Exception as exc:  # noqa: BLE001
        raise InvalidImage(f"corrupt image: {exc}") from exc


def save_photo(photos_dir: Path, data: bytes, taken_at: datetime) -> str:
    rel = Path(taken_at.strftime("%Y/%m/%d")) / f"{taken_at:%H%M%S}-{uuid.uuid4().hex[:8]}.jpg"
    dest = photos_dir / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return rel.as_posix()


def make_thumbnail(photos_dir: Path, thumbs_dir: Path, rel: str, size: int) -> str:
    dest = thumbs_dir / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(photos_dir / rel) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((size, size))
        img.save(dest, "JPEG", quality=82)
    return rel


def delete_files(photos_dir: Path, thumbs_dir: Path, rel: str, thumb_rel: str | None) -> None:
    (photos_dir / rel).unlink(missing_ok=True)
    if thumb_rel:
        (thumbs_dir / thumb_rel).unlink(missing_ok=True)
