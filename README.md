# esp-birdcam

**A bird feeder camera that recognizes its visitors.** A cheap ESP32-CAM watches the feeder, notices
when a bird lands and takes a burst of high-resolution photos. A self-hosted web gallery groups the
photos into visits, recognizes the species with on-device ML (no cloud) and keeps an observation
journal of who came to the feeder and when.

![Visits in the gallery](docs/screenshots/visits.jpg)

| Visit detail with species suggestions | Observation journal |
|---|---|
| ![Visit detail](docs/screenshots/visit.jpg) | ![Journal](docs/screenshots/journal.jpg) |

Features:
- **motion detection on the camera itself**, no PIR sensor: low-resolution analysis at ~10 fps,
  a switch to 1600×1200 for the photos;
- **visits instead of loose photos**: photos close in time form one visit, with a species vote across
  them and one click to confirm, correct or reject;
- **species recognition** with a bird detector and a bird classifier running on the server
  (EfficientDet-Lite0 + Google AIY birds_V1, TFLite, about 20 ms per photo on a CPU);
- **observation journal** drafted from the day's visits: species, number of birds, notes;
- **statistics**: visits per species and per hour of the day;
- **camera tab**: live preview, status and runtime tuning of the detection, OTA firmware updates;
- **English and Polish UI**; species are keyed by their Latin names, with common names per language;
- **one Docker container** on any home server or PC, data stays at home.

## Installation

### What you need

- ESP32-CAM AI-Thinker with 4 MB PSRAM and an **ESP32-CAM-MB** USB board for flashing (often sold
  together), a 5 V / 2 A power supply and a weatherproof housing. Details: [docs/hardware.md](docs/hardware.md).
- A Linux or macOS machine on the same network that stays on (a home server, a NAS with Docker,
  a Raspberry Pi 4/5 or a PC) with **Docker** (compose included).
- For flashing: **[uv](https://docs.astral.sh/uv/)** (the setup runs PlatformIO through it) or
  **[PlatformIO](https://platformio.org/install/cli)**.
- A 2.4 GHz Wi-Fi network at the feeder (the ESP32 does not support 5 GHz).

### Quick setup

Connect the ESP32-CAM (on the MB board) to the machine over USB and run:

```sh
git clone <this repository> esp-birdcam && cd esp-birdcam
tools/setup.py
```

The setup:
1. downloads the ML models and starts the gallery server in Docker (`deploy/docker-compose.yml`);
2. creates the camera's access token;
3. asks for the Wi-Fi network and password and writes `firmware/include/secrets.h`;
4. builds and flashes the firmware over USB;
5. waits for the camera to join the Wi-Fi and checks that it answers.

Then open the gallery at the address it prints (`http://<this machine>:8077`). If the server runs on
another machine, start it there first and pass its address: `tools/setup.py --server-url http://server:8077`
(see `tools/setup.py --help`).

### Manual setup

1. **Server.** On the machine that will run the gallery:
   ```sh
   tools/fetch_models.sh                                   # ML models (~8 MB, Apache-2.0)
   cd deploy
   echo "BIRDCAM_TZ=Europe/Warsaw" > .env                  # your time zone
   docker compose up -d --build
   docker exec birdcam python -m app.cli token feeder      # prints the camera token
   ```
   Open port 8077 in the firewall for your local network only, and give the machine a fixed address
   (DHCP reservation): the camera has it in its configuration.
2. **Firmware.**
   ```sh
   cd firmware
   cp include/secrets.h.example include/secrets.h          # Wi-Fi, server URL, token, OTA password
   pio run -t upload && pio device monitor
   ```
   If your system `pio` is broken: `uvx --python 3.12 --from platformio --with intelhex pio run -t upload`.
3. **Mounting.** Put the camera 25–50 cm from where the birds land, set the focus with the live preview
   and limit detection to the feeder area if branches or sky move in the frame:
   [docs/hardware.md](docs/hardware.md), [docs/tuning.md](docs/tuning.md).

To build the image on one machine and run it on another: `tools/deploy.sh user@server`.

## Using the gallery

The [user guide](docs/user-guide.md) describes every tab. In short:

- **Visits:** each card is one visit with the suggested species and its confidence. Open it, check the
  photos, then **Confirm** (or pick another species) or **Reject**. "Empty and rejected" lists false
  triggers; delete them in one go with **Delete all**.
- **Gallery:** all photos by day and species.
- **Journal:** choose a day and press **Draft from visits**: one entry per species with the largest
  number of birds seen at once. Correct and **Approve** the drafts, or add observations by hand.
- **Statistics:** visits per species and per hour of the day for the last 7–365 days.
- **Camera:** live preview for framing and focus, camera status and detection settings, saved on the
  camera.
- The language switch (EN/PL) is in the top right corner; `?lang=pl` in the URL selects it too.

## How it works

```
ESP32-CAM: VGA frame → motion analysis (~10 fps) → switch to 1600×1200 → burst of 4 photos → back to VGA
     │ HTTP POST /api/ingest (JPEG + device token)
     ▼
backend (FastAPI + SQLite): storage, visits, analysis queue
     │ EfficientDet-Lite0: is there a bird (box) → AIY birds_V1 on the crop: top-3 species
     ▼
frontend (React): visits · gallery · journal · statistics · camera
```

- **Camera:** the firmware decodes VGA frames at 1/8 scale, compares them block by block with a
  running-average background and, after a confirmed change, switches to UXGA and takes a burst.
  Parameters and diagnostics: [docs/tuning.md](docs/tuning.md).
- **Visit:** photos from one camera separated by at most 45 s. The species is a vote across the photos.
  Status: `auto` (confidence ≥ 60%), `needs_review`, `empty` (no bird detected), `confirmed`, `rejected`.
- **Retention:** empty frames are deleted after 7 days; photos with birds are kept.
- **Species:** the list in `backend/app/species.py` covers Central European feeder birds (Latin name,
  English and Polish names, synonyms used by the classifier). AIY birds_V1 does not know the willow tit,
  crested tit or lesser spotted woodpecker; confirm those manually.
- **API:** JSON under `/api`, interactive docs at `/docs`. There is no user authentication (only the
  camera's upload needs a token): keep the gallery on your local network or behind a reverse proxy
  with authentication.

Server settings (environment variables): `BIRDCAM_VISIT_GAP_S` (45), `BIRDCAM_BIRD_THRESHOLD` (0.5),
`BIRDCAM_SPECIES_AUTO_THRESHOLD` (0.6), `BIRDCAM_DETECT_TILES` (3x2: detection also on overlapping tiles,
for small birds; `off` = whole image only), `BIRDCAM_EMPTY_RETENTION_DAYS` (7), `BIRDCAM_ENABLE_ML` (1),
`BIRDCAM_DATA_DIR`, `BIRDCAM_MODELS_DIR`, `BIRDCAM_FRONTEND_DIST`. See `backend/app/config.py`.
After raising `BIRDCAM_BIRD_THRESHOLD`, the server re-filters already processed photos on startup from
the stored detections (also `python -m app.cli rethreshold`); lowering it applies only to new photos.

## Development

| Directory | Contents |
|---|---|
| `firmware/` | PlatformIO, Arduino, ESP32-CAM AI-Thinker |
| `backend/` | FastAPI, SQLModel, ML worker (TFLite) |
| `frontend/` | Vite + React + TypeScript; UI strings in `src/i18n.ts` |
| `tools/` | `setup.py`, `fetch_models.sh`, `deploy.sh`, `simulate_camera.py` (testing without hardware) |
| `deploy/` | `docker-compose.yml` |
| `docs/` | user guide, hardware, tuning |

```sh
tools/fetch_models.sh
cd backend && uv sync --extra ml
uv run uvicorn app.main:app_factory --factory --host 0.0.0.0 --port 8077   # API on :8077
cd frontend && npm install && npm run dev                                  # UI with hot reload, proxies /api
tools/simulate_camera.py --token <TOKEN> --burst 3 photos/*.jpg            # feed photos without a camera
```

Tests:

```sh
cd backend && uv run pytest        # API, visits, journal, retention, migrations; real models if present
cd frontend && npm run build       # type check and build
cd firmware && pio run             # firmware build
```

To add a UI language, add a dictionary in `frontend/src/i18n.ts` and the species names in
`backend/app/species.py`.

## License

MIT, see [LICENSE](LICENSE).

The ML models are not part of this repository: `tools/fetch_models.sh` downloads them from their
publishers (EfficientDet-Lite0 by TensorFlow and Google AIY Vision birds_V1, both Apache-2.0).
The bird photos in the screenshots come from Wikimedia Commons under their own licenses, see
[docs/screenshots/CREDITS.md](docs/screenshots/CREDITS.md).
