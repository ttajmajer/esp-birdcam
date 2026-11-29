"""Backend settings: environment variables prefixed with BIRDCAM_."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _env(name: str, default: str) -> str:
    return os.environ.get(f"BIRDCAM_{name}", default)


@dataclass
class Settings:
    data_dir: Path
    models_dir: Path
    frontend_dist: Path
    # photos from one device separated by <= visit_gap_s belong to the same visit
    visit_gap_s: int = 45
    thumb_size: int = 480
    max_upload_bytes: int = 6 * 1024 * 1024
    # detector threshold for "is there a bird in the photo"
    bird_threshold: float = 0.35
    # species confidence above which a visit needs no manual confirmation
    species_auto_threshold: float = 0.6
    empty_retention_days: int = 7
    enable_ml: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            data_dir=Path(_env("DATA_DIR", str(ROOT / "data"))),
            models_dir=Path(_env("MODELS_DIR", str(ROOT / "backend" / "models"))),
            frontend_dist=Path(_env("FRONTEND_DIST", str(ROOT / "frontend" / "dist"))),
            visit_gap_s=int(_env("VISIT_GAP_S", "45")),
            bird_threshold=float(_env("BIRD_THRESHOLD", "0.35")),
            species_auto_threshold=float(_env("SPECIES_AUTO_THRESHOLD", "0.6")),
            empty_retention_days=int(_env("EMPTY_RETENTION_DAYS", "7")),
            enable_ml=_env("ENABLE_ML", "1") not in ("0", "false", "no"),
        )

    @property
    def photos_dir(self) -> Path:
        return self.data_dir / "photos"

    @property
    def thumbs_dir(self) -> Path:
        return self.data_dir / "thumbs"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "birdcam.sqlite3"
