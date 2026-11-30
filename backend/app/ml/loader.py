"""Load models from models/. A missing file or runtime means the pipeline skips that step."""

from __future__ import annotations

import logging
from pathlib import Path

from .base import Classifier, Detector, Pipeline, TiledDetector

log = logging.getLogger("birdcam.ml")


def load_pipeline(
    models_dir: Path,
    bird_threshold: float,
    allowed_labels: set[str] | None,
    enabled: bool = True,
    tiles: tuple[int, int] | None = (3, 2),
) -> Pipeline:
    detector: Detector | None = None
    classifier: Classifier | None = None
    if enabled:
        try:
            from .tflite import load_classifier, load_detector
        except ImportError as exc:
            log.warning("ML disabled: no TFLite runtime (%s). Install it with: uv sync --extra ml", exc)
        else:
            detector = load_detector(models_dir)
            if detector is not None and tiles:
                detector = TiledDetector(detector, *tiles)
            classifier = load_classifier(models_dir)
    log.info("ML pipeline: detector=%s, classifier=%s",
             detector.name if detector else None, classifier.name if classifier else None)
    return Pipeline(detector, classifier, bird_threshold=bird_threshold, allowed_labels=allowed_labels)
