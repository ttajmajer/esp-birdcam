from __future__ import annotations

import json
from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import event, inspect, text
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine, select

from .models import Species
from .species import FEEDER_SPECIES


def make_engine(url: str) -> Engine:
    engine = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _record):  # noqa: ANN001
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    return engine


def _migrate(engine: Engine) -> None:
    """Small in-place migrations for databases created by earlier versions."""
    insp = inspect(engine)
    if "species" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("species")}
        with engine.begin() as conn:
            if "names" not in cols:
                conn.execute(text("ALTER TABLE species ADD COLUMN names VARCHAR NOT NULL DEFAULT '{}'"))
            # single-language name columns of earlier versions; names are now refilled from species.py
            for old in ("name_pl", "name"):
                if old in cols:
                    conn.execute(text(f"ALTER TABLE species DROP COLUMN {old}"))


def init_db(engine: Engine) -> None:
    _migrate(engine)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        known = {sp.latin: sp for sp in s.exec(select(Species))}
        for latin, names, aliases in FEEDER_SPECIES:
            names_json = json.dumps(names, ensure_ascii=False, sort_keys=True)
            sp = known.get(latin)
            if sp is None:
                s.add(Species(latin=latin, names=names_json, aliases=aliases))
            elif (sp.names, sp.aliases) != (names_json, aliases):
                sp.names, sp.aliases = names_json, aliases
                s.add(sp)
        s.commit()


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as s:
        yield s
