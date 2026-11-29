"""Real model test: runs when models/ has the files and data/samples/ has photos."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "backend" / "models"
SAMPLES = ROOT / "data" / "samples"
EXPECTED = {
    "Great_tit": "Parus major",
    "Eurasian_blue_tit": "Cyanistes caeruleus",
    "Eurasian_nuthatch": "Sitta europaea",
    "European_robin": "Erithacus rubecula",
}

tflite = pytest.importorskip("app.ml.tflite")
pytestmark = pytest.mark.skipif(
    not (MODELS / "detector.tflite").exists() or not (MODELS / "birds_classifier.tflite").exists(),
    reason="no models (tools/fetch_models.sh)",
)


@pytest.fixture(scope="module")
def pipeline():
    from app.ml.base import Pipeline
    from app.species import FEEDER_SPECIES

    allowed = {latin for latin, _, _ in FEEDER_SPECIES}
    return Pipeline(tflite.load_detector(MODELS), tflite.load_classifier(MODELS), allowed_labels=allowed)


def test_empty_frame_has_no_bird(pipeline):
    assert pipeline.analyze(Image.new("RGB", (1024, 768), (60, 110, 50))).has_bird is False


@pytest.mark.parametrize("stem,latin", EXPECTED.items())
def test_sample_species(pipeline, stem, latin):
    path = SAMPLES / f"{stem}.jpg"
    if not path.exists():
        pytest.skip(f"missing {path}")
    r = pipeline.analyze(Image.open(path))
    assert r.has_bird
    assert r.predictions[0].label == latin
