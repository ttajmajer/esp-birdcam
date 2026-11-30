"""Admin tools: python -m app.cli add-device <name> | rotate-token <name> | token <name> | devices | purge | rethreshold

`token` creates the device or rotates its token, and prints only the token (for scripts)."""

from __future__ import annotations

import argparse

from sqlmodel import Session, select

from .config import Settings
from .db import init_db, make_engine
from .models import Device
from .services import create_device, rotate_token
from .worker import purge_empty, reapply_threshold


def main() -> None:
    ap = argparse.ArgumentParser(prog="birdcam")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("devices")
    sub.add_parser("purge")
    sub.add_parser("rethreshold")
    for name in ("add-device", "rotate-token", "token"):
        p = sub.add_parser(name)
        p.add_argument("name")
    args = ap.parse_args()

    st = Settings.from_env()
    st.data_dir.mkdir(parents=True, exist_ok=True)
    engine = make_engine(f"sqlite:///{st.db_path}")
    init_db(engine)
    with Session(engine) as s:
        if args.cmd == "devices":
            for d in s.exec(select(Device)):
                print(f"{d.id}\t{d.name}\tlast seen: {d.last_seen}\tIP: {d.last_ip}")
        elif args.cmd == "add-device":
            dev, token = create_device(s, args.name)
            print(f"device {dev.name} (id {dev.id}). Token (put it in firmware/include/secrets.h):\n{token}")
        elif args.cmd == "rotate-token":
            dev = s.exec(select(Device).where(Device.name == args.name)).first()
            if dev is None:
                raise SystemExit(f"no such device: {args.name}")
            print(rotate_token(s, dev))
        elif args.cmd == "token":
            dev = s.exec(select(Device).where(Device.name == args.name)).first()
            print(rotate_token(s, dev) if dev else create_device(s, args.name)[1])
        elif args.cmd == "purge":
            print(f"removed {purge_empty(engine, st)} empty frames")
        elif args.cmd == "rethreshold":
            n = reapply_threshold(engine, st, has_detector=True)
            print(f"threshold {st.bird_threshold}: {n} photos no longer count as birds")


if __name__ == "__main__":
    main()
