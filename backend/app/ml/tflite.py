"""TFLite models (ai-edge-litert):
- detector: EfficientDet-Lite0 (COCO, NMS built into the model), class "bird";
- classifier: Google AIY birds_V1 (MobileNet, 964 species + background).

Files in models/: detector.tflite, birds_classifier.tflite, birds_labels.csv (see models/README.md).
"""

from __future__ import annotations

import csv
import logging
import threading
import zipfile
from pathlib import Path

import numpy as np
from ai_edge_litert.interpreter import Interpreter
from PIL import Image

from .base import Detection, Prediction

log = logging.getLogger("birdcam.ml")


class _Model:
    def __init__(self, path: Path, threads: int = 2) -> None:
        self.interp = Interpreter(model_path=str(path), num_threads=threads)
        self.interp.allocate_tensors()
        self.inp = self.interp.get_input_details()[0]
        self.outs = self.interp.get_output_details()
        self.lock = threading.Lock()
        _, self.h, self.w, _ = self.inp["shape"]

    def run(self, img: Image.Image) -> list[np.ndarray]:
        arr = np.asarray(img.convert("RGB").resize((self.w, self.h), Image.BILINEAR))
        if self.inp["dtype"] == np.float32:
            arr = arr.astype(np.float32) / 127.5 - 1.0
        else:
            arr = arr.astype(self.inp["dtype"])
        with self.lock:
            self.interp.set_tensor(self.inp["index"], arr[None, ...])
            self.interp.invoke()
            return [self.interp.get_tensor(o["index"]).copy() for o in self.outs]


class EfficientDetBirdDetector:
    def __init__(self, path: Path) -> None:
        self.model = _Model(path)
        self.name = f"efficientdet-lite0 ({path.name})"
        labels = self._embedded_labels(path)
        self.bird_class = labels.index("bird") if "bird" in labels else 15

    @staticmethod
    def _embedded_labels(path: Path) -> list[str]:
        try:
            with zipfile.ZipFile(path) as z:
                return z.read("labelmap.txt").decode().splitlines()
        except (zipfile.BadZipFile, KeyError):
            return []

    def detect(self, img: Image.Image) -> list[Detection]:
        outs = self.model.run(img)
        boxes = next(o for o in outs if o.ndim == 3)[0]
        flat = [o[0] for o in outs if o.ndim == 2]
        # classes are integers stored as floats; scores are fractions
        classes = next(a for a in flat if np.allclose(a, np.round(a)))
        scores = next(a for a in flat if a is not classes)
        dets = []
        for (y0, x0, y1, x1), c, s in zip(boxes, classes, scores):
            if int(round(c)) == self.bird_class and s > 0.05:
                box = tuple(float(np.clip(v, 0, 1)) for v in (x0, y0, x1, y1))
                dets.append(Detection(float(s), box))
        return dets


class AiyBirdClassifier:
    def __init__(self, path: Path, labels_csv: Path) -> None:
        self.model = _Model(path)
        self.name = f"aiy-birds-v1 ({path.name})"
        self.labels: dict[int, str] = {}
        with open(labels_csv, newline="") as f:
            for row in csv.DictReader(f):
                self.labels[int(row["id"])] = row["name"]
        q = self.model.outs[0]["quantization"]
        self.scale, self.zero = (q[0] or 1.0), q[1]

    def classify(self, img: Image.Image) -> list[Prediction]:
        raw = self.model.run(img)[0][0].astype(np.float32)
        probs = (raw - self.zero) * self.scale
        top = np.argsort(probs)[::-1][:20]
        return [Prediction(self.labels.get(int(i), str(i)), float(probs[i])) for i in top]


def load_detector(models_dir: Path) -> EfficientDetBirdDetector | None:
    p = models_dir / "detector.tflite"
    if not p.exists():
        log.warning("missing %s: bird detection disabled", p)
        return None
    return EfficientDetBirdDetector(p)


def load_classifier(models_dir: Path) -> AiyBirdClassifier | None:
    p, labels = models_dir / "birds_classifier.tflite", models_dir / "birds_labels.csv"
    if not (p.exists() and labels.exists()):
        log.warning("missing %s or %s: species recognition disabled", p, labels)
        return None
    return AiyBirdClassifier(p, labels)
