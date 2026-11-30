from __future__ import annotations

from datetime import datetime, timedelta

from PIL import Image

from app.ml.base import Pipeline, Prediction, crop_box
from app.worker import purge_empty
from app.models import Photo, Visit
from sqlmodel import Session, select
from tests.conftest import jpeg


def test_crop_box_square_within_image():
    img = Image.new("RGB", (1000, 500))
    c = crop_box(img, (0.9, 0.8, 1.0, 1.0))
    assert c.size[0] <= 1000 and c.size[1] <= 500
    assert c.size[0] > 0 and c.size[1] > 0


def test_pipeline_without_detector_uses_background_label():
    class Cls:
        name = "c"

        def classify(self, img):
            return [Prediction("background", 0.9), Prediction("Parus major", 0.05)]

    res = Pipeline(None, Cls()).analyze(Image.new("RGB", (64, 64)))
    assert res.has_bird is False
    assert res.predictions[0].label == "Parus major"


def test_pipeline_without_models_is_unknown():
    res = Pipeline(None, None).analyze(Image.new("RGB", (64, 64)))
    assert res.has_bird is None and res.predictions == []


async def test_purge_empty(app, client, token, settings):
    old = (datetime.now() - timedelta(days=3)).timestamp()
    r = await client.post("/api/ingest", content=jpeg(bird=False),
                          headers={"X-Device-Token": token, "X-Capture-Time": str(old)})
    await app.state.worker.join()
    settings.empty_retention_days = 1
    assert purge_empty(app.state.engine, settings) == 1
    with Session(app.state.engine) as s:
        assert s.exec(select(Photo)).all() == []
        assert s.get(Visit, r.json()["visit_id"]) is None


def test_migrates_polish_species_column(tmp_path):
    import json
    import sqlite3

    from app.db import init_db, make_engine

    db = tmp_path / "old.sqlite3"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE species (id INTEGER PRIMARY KEY, latin VARCHAR UNIQUE, name_pl VARCHAR, aliases VARCHAR, feeder BOOLEAN)")
    con.execute("INSERT INTO species VALUES (1, 'Parus major', 'bogatka', '', 1)")
    con.commit()
    con.close()

    init_db(make_engine(f"sqlite:///{db}"))
    con = sqlite3.connect(db)
    sid, names = con.execute("SELECT id, names FROM species WHERE latin = 'Parus major'").fetchone()
    assert sid == 1 and json.loads(names) == {"en": "Great tit", "pl": "bogatka"}
    cols = {r[1] for r in con.execute("PRAGMA table_info(species)")}
    assert "name_pl" not in cols
    assert con.execute("SELECT count(*) FROM species").fetchone()[0] > 30


async def test_reapply_threshold_hides_weak_detections(app, client, token, settings):
    import json

    from app.worker import reapply_threshold

    r = await client.post("/api/ingest", content=jpeg(), headers={"X-Device-Token": token})
    await app.state.worker.join()
    vid = r.json()["visit_id"]
    with Session(app.state.engine) as s:
        p = s.exec(select(Photo)).one()
        p.boxes_json = json.dumps([[0.2, 0.2, 0.6, 0.6, 0.4]])  # as if detected with the old 0.35 threshold
        p.bird_score = 0.4
        s.add(p)
        s.commit()

    settings.bird_threshold = 0.5
    assert reapply_threshold(app.state.engine, settings, has_detector=True) == 1
    assert reapply_threshold(app.state.engine, settings, has_detector=True) == 0
    with Session(app.state.engine) as s:
        p = s.exec(select(Photo)).one()
        assert p.has_bird is False and p.bird_count == 0 and p.boxes_json is None
        assert s.get(Visit, vid).status == "empty"
