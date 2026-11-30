"""Tiled detection: tile boxes map back to the whole image and duplicates merge."""

from PIL import Image

from app.config import _parse_tiles
from app.ml.base import Detection, TiledDetector, merge_detections


class FakeDetector:
    """Finds a "bird" only when the image is small enough that the bird fills >= 10% of it."""

    name = "fake"

    def __init__(self, bird_px: tuple[int, int, int, int]) -> None:
        self.bird = bird_px  # in full-image pixels
        self.full_size: tuple[int, int] | None = None

    def detect(self, img: Image.Image) -> list[Detection]:
        w, h = img.size
        ox, oy = img.info.get("origin", (0, 0))
        x0, y0, x1, y1 = self.bird
        if (x1 - x0) / w < 0.1:
            return []
        return [Detection(0.8, ((x0 - ox) / w, (y0 - oy) / h, (x1 - ox) / w, (y1 - oy) / h))]


class TiledFake(TiledDetector):
    def detect(self, img):  # pass the tile origin to the fake through img.info
        w, h = img.size
        dets = list(self.inner.detect(img))
        for x0, y0, x1, y1 in self.tiles(w, h):
            tile = img.crop((x0, y0, x1, y1))
            tile.info["origin"] = (x0, y0)
            tw, th = x1 - x0, y1 - y0
            for d in self.inner.detect(tile):
                b = d.box
                dets.append(Detection(d.score, ((x0 + b[0] * tw) / w, (y0 + b[1] * th) / h,
                                                (x0 + b[2] * tw) / w, (y0 + b[3] * th) / h)))
        return merge_detections(dets)


def test_tiles_cover_the_image_with_overlap():
    t = TiledDetector(FakeDetector((0, 0, 1, 1)), 3, 2)
    tiles = t.tiles(1600, 1200)
    assert len(tiles) == 6
    assert min(x0 for x0, *_ in tiles) == 0 and max(x1 for *_, x1, _ in tiles) == 1600
    assert max(y1 for *_, y1 in tiles) == 1200
    assert tiles[1][0] < tiles[0][2]  # neighbours overlap


def test_small_bird_found_only_in_tiles_and_mapped_back():
    bird = (1000, 300, 1100, 380)  # 100 px of 1600 = 6% of the width
    img = Image.new("RGB", (1600, 1200))
    assert FakeDetector(bird).detect(img) == []
    dets = TiledFake(FakeDetector(bird), 3, 2).detect(img)
    assert len(dets) == 1  # found in two overlapping tiles, merged into one
    x0, y0, x1, y1 = dets[0].box
    assert abs(x0 * 1600 - 1000) < 1 and abs(y1 * 1200 - 380) < 1


def test_merge_keeps_separate_birds():
    a = Detection(0.9, (0.1, 0.1, 0.2, 0.2))
    b = Detection(0.6, (0.12, 0.12, 0.19, 0.19))  # inside a: duplicate
    c = Detection(0.7, (0.6, 0.6, 0.7, 0.7))
    assert merge_detections([b, c, a]) == [a, c]


def test_parse_tiles():
    assert _parse_tiles("3x2") == (3, 2)
    assert _parse_tiles("2") == (2, 2)
    assert _parse_tiles("off") is None and _parse_tiles("1x1") is None
