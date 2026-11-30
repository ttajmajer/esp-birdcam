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


def _iou_or_contained(a: Detection, b: Detection) -> float:
    """Intersection over the smaller box: also merges a bird cut in half at a tile edge."""
    ix = max(0.0, min(a.box[2], b.box[2]) - max(a.box[0], b.box[0]))
    iy = max(0.0, min(a.box[3], b.box[3]) - max(a.box[1], b.box[1]))
    inter = ix * iy
    area = lambda d: max(1e-9, (d.box[2] - d.box[0]) * (d.box[3] - d.box[1]))  # noqa: E731
    return inter / min(area(a), area(b))


def merge_detections(dets: list[Detection], overlap: float = 0.5) -> list[Detection]:
    """Greedy non-maximum suppression across the full image and the tiles."""
    kept: list[Detection] = []
    for d in sorted(dets, key=lambda d: d.score, reverse=True):
        if all(_iou_or_contained(d, k) < overlap for k in kept):
            kept.append(d)
    return kept


class TiledDetector:
    """Runs a detector on the whole image and on overlapping tiles.

    Small detectors (EfficientDet-Lite0 takes 320x320) miss birds that are a few percent of a
    1600x1200 photo: a magpie 80 px wide shrinks to 16 px. On a 3x2 grid each tile is scaled down
    about 2.5x less, so such a bird stays recognizable.
    """

    def __init__(self, inner: Detector, cols: int, rows: int, overlap: float = 0.25) -> None:
        self.inner, self.cols, self.rows, self.overlap = inner, cols, rows, overlap
        self.name = f"{inner.name}, tiles {cols}x{rows}"

    def tiles(self, w: int, h: int) -> list[tuple[int, int, int, int]]:
        tw = w / (self.cols - (self.cols - 1) * self.overlap)
        th = h / (self.rows - (self.rows - 1) * self.overlap)
        out = []
        for j in range(self.rows):
            for i in range(self.cols):
                x0, y0 = i * tw * (1 - self.overlap), j * th * (1 - self.overlap)
                out.append((round(x0), round(y0), min(w, round(x0 + tw)), min(h, round(y0 + th))))
        return out

    def detect(self, img: Image.Image) -> list[Detection]:
        w, h = img.size
        dets = list(self.inner.detect(img))
        for x0, y0, x1, y1 in self.tiles(w, h):
            tw, th = x1 - x0, y1 - y0
            for d in self.inner.detect(img.crop((x0, y0, x1, y1))):
                bx0, by0, bx1, by1 = d.box
                dets.append(Detection(d.score, (
                    (x0 + bx0 * tw) / w, (y0 + by0 * th) / h, (x0 + bx1 * tw) / w, (y0 + by1 * th) / h,
                )))
        return merge_detections(dets)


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
            raw = self.detector.detect(img)
            dets = sorted((d for d in raw if d.score >= self.bird_threshold), key=lambda d: d.score, reverse=True)
            result.detections = dets
            result.has_bird = bool(dets)
            # the best score even below the threshold: shows how close a missed bird was
            result.bird_score = max((d.score for d in raw), default=0.0)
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
