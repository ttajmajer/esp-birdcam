from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session

from .api import devices, gallery, ingest, journal
from .config import Settings
from .db import init_db, make_engine
from .ml.base import Pipeline
from .ml.loader import load_pipeline
from .services import species_label_map
from .worker import Worker, purge_empty, reapply_threshold

log = logging.getLogger("birdcam")


def create_app(settings: Settings | None = None, pipeline: Pipeline | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    for d in (settings.data_dir, settings.photos_dir, settings.thumbs_dir):
        d.mkdir(parents=True, exist_ok=True)

    engine = make_engine(f"sqlite:///{settings.db_path}")
    init_db(engine)

    if pipeline is None:
        with Session(engine) as s:
            allowed = set(species_label_map(s))
        pipeline = load_pipeline(settings.models_dir, settings.bird_threshold, allowed, settings.enable_ml, settings.detect_tiles)

    n = reapply_threshold(engine, settings, pipeline.detector is not None)
    if n:
        log.info("threshold %.2f: %d photos no longer count as birds", settings.bird_threshold, n)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        worker = Worker(engine, settings, pipeline)
        app.state.worker = worker
        await worker.start()

        async def purge_loop():
            while True:
                try:
                    n = await asyncio.to_thread(purge_empty, engine, settings)
                    if n:
                        log.info("retention: removed %d empty frames", n)
                except Exception:  # noqa: BLE001
                    log.exception("retention failed")
                await asyncio.sleep(6 * 3600)

        purge = asyncio.create_task(purge_loop())
        yield
        purge.cancel()
        await worker.stop()

    app = FastAPI(title="birdcam", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.pipeline = pipeline

    app.include_router(ingest.router)
    app.include_router(gallery.router)
    app.include_router(journal.router)
    app.include_router(devices.router)
    app.mount("/media/photos", StaticFiles(directory=settings.photos_dir), name="photos")
    app.mount("/media/thumbs", StaticFiles(directory=settings.thumbs_dir), name="thumbs")

    dist: Path = settings.frontend_dist
    if (dist / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            f = dist / path
            if path and f.is_file() and dist in f.resolve().parents:
                return FileResponse(f)
            return FileResponse(dist / "index.html")

    return app


def app_factory() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return create_app()
