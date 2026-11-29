"""Model interfaces and the photo analysis pipeline: bird detection -> crop -> species."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from PIL import Image


@dataclass
class Detection:
    score: float
    box: tuple[float, float, float, float]  # x0, y0, x1, y1 normalized to 0..1


@dataclass
class Prediction:
    label: str  # Latin name or "background"
    score: float


class Detector(Protocol):
    name: str

    def detect(self, img: Image.Image) -> list[Detection]: ...


class Classifier(Protocol):
    name: str

    def classify(self, img: Image.Image) -> list[Prediction]:
        """Predictions sorted by descending score."""
        ...


@dataclass
class Analysis:
    has_bird: bool | None  # None = no models, unknown
    bird_score: float | None = None
    detections: list[Detection] = field(default_factory=list)
    predictions: list[Prediction] = field(default_factory=list)


def crop_box(img: Image.Image, box: tuple[float, float, float, float], margin: float = 0.15) -> Image.Image:
    """Crop around the box, enlarged by a margin and squared."""
    w, h = img.size
    x0, y0, x1, y1 = box[0] * w, box[1] * h, box[2] * w, box[3] * h
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    side = max(x1 - x0, y1 - y0) * (1 + 2 * margin)
    side = max(side, 32)
    left, top = max(0, cx - side / 2), max(0, cy - side / 2)
    right, bottom = min(w, cx + side / 2), min(h, cy + side / 2)
    return img.crop((int(left), int(top), int(right), int(bottom)))


class Pipeline:
    def __init__(
        self,
        detector: Detector | None,
        classifier: Classifier | None,
        bird_threshold: float = 0.35,
        top_k: int = 3,
        allowed_labels: set[str] | None = None,
    ) -> None:
        self.detector = detector
        self.classifier = classifier
        self.bird_threshold = bird_threshold
        self.top_k = top_k
        self.allowed_labels = allowed_labels

    @property
    def describe(self) -> dict:
        return {
            "detector": self.detector.name if self.detector else None,
            "classifier": self.classifier.name if self.classifier else None,
        }

    def analyze(self, img: Image.Image) -> Analysis:
        img = img.convert("RGB")
        crop = img
        result = Analysis(has_bird=None)

        if self.detector is not None:
            dets = [d for d in self.detector.detect(img) if d.score >= self.bird_threshold]
            dets.sort(key=lambda d: d.score, reverse=True)
            result.detections = dets
            result.has_bird = bool(dets)
            result.bird_score = dets[0].score if dets else 0.0
            if not dets:
                return result
            # classify the largest bird (the best visible one)
            biggest = max(dets, key=lambda d: (d.box[2] - d.box[0]) * (d.box[3] - d.box[1]))
            crop = crop_box(img, biggest.box)

        if self.classifier is not None:
            preds = self.classifier.classify(crop)
            if self.detector is None and preds and preds[0].label == "background":
                result.has_bird = preds[0].score < 0.5
            preds = [p for p in preds if p.label != "background"]
            if self.allowed_labels is not None:
                preds = [p for p in preds if p.label in self.allowed_labels]
            result.predictions = preds[: self.top_k]
        return result
