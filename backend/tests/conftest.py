from __future__ import annotations

import io

import httpx
import pytest
from PIL import Image
from sqlmodel import Session

from app.config import Settings
from app.main import create_app
from app.ml.base import Detection, Pipeline, Prediction
from app.services import create_device


class FakeDetector:
    """There is a bird in the photo when the center of the frame is red."""

    name = "fake-det"

    def detect(self, img):
        r, g, b = img.getpixel((img.width * 13 // 32, img.height * 95 // 240))
        return [Detection(0.9, (0.2, 0.2, 0.6, 0.6))] if r > 200 and g < 50 else []


class FakeClassifier:
    """The species depends on the blue channel of the center pixel (of the crop)."""

    name = "fake-cls"

    def classify(self, img):
        w, h = img.size
        b = img.getpixel((w // 2, h // 2))[2]
        if b > 200:
            return [Prediction("Cyanistes caeruleus", 0.9), Prediction("Parus major", 0.05)]
        if b > 100:
            return [Prediction("Homo sapiens", 0.5), Prediction("Parus major", 0.4)]
        return [Prediction("Parus major", 0.8), Prediction("Sitta europaea", 0.1)]


def jpeg(bird: bool = True, blue: int = 0) -> bytes:
    img = Image.new("RGB", (320, 240), (40, 120, 40))
    if bird:
        for x in range(60, 200):
            for y in range(40, 150):
                img.putpixel((x, y), (255, 0, blue))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=100)
    return buf.getvalue()


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path / "data", models_dir=tmp_path / "models", frontend_dist=tmp_path / "dist")


@pytest.fixture
def pipeline():
    return Pipeline(FakeDetector(), FakeClassifier(), bird_threshold=0.35,
                    allowed_labels={"Parus major", "Cyanistes caeruleus", "Sitta europaea"})


@pytest.fixture
async def app(settings, pipeline):
    app = create_app(settings, pipeline)
    async with app.router.lifespan_context(app):
        yield app


@pytest.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def token(app):
    with Session(app.state.engine) as s:
        _, tok = create_device(s, "feeder")
    return tok
