#!/usr/bin/env python3
"""ESP32-CAM simulator: posts photos to /api/ingest the way the firmware does (bursts = visits).

Examples:
  tools/simulate_camera.py --token TOKEN photos/*.jpg            # every file = a separate visit
  tools/simulate_camera.py --token TOKEN --burst 4 photos/*.jpg  # 4 consecutive files = one burst
Token: python -m app.cli add-device feeder (in backend/), or the BIRDCAM_TOKEN variable.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path


def send(url: str, token: str, data: bytes, event_id: str, seq: int, t: float) -> str:
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "image/jpeg",
            "X-Device-Token": token,
            "X-Event-Id": event_id,
            "X-Seq": str(seq),
            "X-Motion-Score": "0.0",
            "X-Capture-Time": f"{t:.3f}",
        },
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read().decode()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="+", type=Path)
    ap.add_argument("--url", default="http://127.0.0.1:8077/api/ingest")
    ap.add_argument("--token", default=os.environ.get("BIRDCAM_TOKEN"))
    ap.add_argument("--burst", type=int, default=1, help="how many consecutive files make one burst")
    ap.add_argument("--gap", type=float, default=0.5, help="interval between photos in a burst [s]")
    ap.add_argument("--visit-gap", type=float, default=120.0,
                    help="time shift between bursts [s], so the backend sees separate visits")
    args = ap.parse_args()
    if not args.token:
        sys.exit("podaj --token albo BIRDCAM_TOKEN")

    files = [p for p in args.images if p.suffix.lower() in (".jpg", ".jpeg")]
    t = time.time() - args.visit_gap * (len(files) // max(args.burst, 1) + 1)
    for i in range(0, len(files), args.burst):
        event = uuid.uuid4().hex[:12]
        for seq, path in enumerate(files[i : i + args.burst]):
            try:
                print(path.name, "→", send(args.url, args.token, path.read_bytes(), event, seq, t))
            except urllib.error.HTTPError as e:
                print(path.name, "→ error", e.code, e.read().decode())
            t += args.gap
        t += args.visit_gap


if __name__ == "__main__":
    main()
