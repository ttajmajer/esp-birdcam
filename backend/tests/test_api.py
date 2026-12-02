from __future__ import annotations

import time
from datetime import date

from tests.conftest import jpeg


async def post(client, token, data, t=None, **headers):
    h = {"X-Device-Token": token, "Content-Type": "image/jpeg"}
    if t is not None:
        h["X-Capture-Time"] = str(t)
    h.update({k.replace("_", "-"): str(v) for k, v in headers.items()})
    return await client.post("/api/ingest", content=data, headers=h)


async def test_ingest_requires_token(client, token):
    r = await client.post("/api/ingest", content=jpeg(), headers={"X-Device-Token": "zly"})
    assert r.status_code == 401


async def test_ingest_rejects_non_jpeg(client, token):
    r = await post(client, token, b"not an image")
    assert r.status_code == 400


async def test_burst_groups_into_one_visit_and_classifies(app, client, token):
    t0 = time.time() - 600
    ids = set()
    for i in range(3):
        r = await post(client, token, jpeg(blue=255), t0 + i * 2, X_Seq=i, X_Motion_Score=12.5)
        assert r.status_code == 201, r.text
        ids.add(r.json()["visit_id"])
    assert len(ids) == 1
    # a second visit after a gap longer than visit_gap_s
    r = await post(client, token, jpeg(blue=0), t0 + 200)
    assert r.json()["visit_id"] not in ids
    await app.state.worker.join()

    visits = (await client.get("/api/visits")).json()
    assert len(visits) == 2
    first = next(v for v in visits if v["id"] in ids)
    species = {s["latin"]: s["id"] for s in (await client.get("/api/species")).json()}
    assert first["photo_count"] == 3
    assert first["status"] == "auto"
    assert first["suggested_species_id"] == species["Cyanistes caeruleus"]
    assert first["cover"]["thumb_url"].startswith("/media/thumbs/")

    detail = (await client.get(f"/api/visits/{first['id']}")).json()
    assert len(detail["photos"]) == 3
    assert detail["photos"][0]["boxes"][0][4] == 0.9
    # the thumbnail and the original are served
    assert (await client.get(detail["photos"][0]["thumb_url"])).status_code == 200
    assert (await client.get(detail["photos"][0]["url"])).status_code == 200


async def test_empty_frames_hidden(app, client, token):
    r = await post(client, token, jpeg(bird=False))
    await app.state.worker.join()
    vid = r.json()["visit_id"]
    assert (await client.get("/api/visits")).json() == []
    allv = (await client.get("/api/visits", params={"hide_empty": False})).json()
    assert allv[0]["id"] == vid and allv[0]["status"] == "empty"
    assert (await client.get("/api/photos")).json() == []


async def test_low_confidence_needs_review_then_confirm(app, client, token):
    r = await post(client, token, jpeg(blue=150))
    await app.state.worker.join()
    vid = r.json()["visit_id"]
    v = (await client.get(f"/api/visits/{vid}")).json()
    # "Homo sapiens" is not on the list and is filtered out; great tit at 0.4 is below the threshold
    assert v["status"] == "needs_review"
    species = {s["latin"]: s["id"] for s in (await client.get("/api/species")).json()}
    assert v["suggested_species_id"] == species["Parus major"]

    r = await client.patch(f"/api/visits/{vid}", json={"confirmed_species_id": species["Sitta europaea"]})
    assert r.json()["status"] == "confirmed"

    drafts = (await client.post("/api/observations/draft", params={"day": date.today().isoformat()})).json()
    assert len(drafts) == 1
    assert drafts[0]["species_id"] == species["Sitta europaea"]
    assert drafts[0]["visit_ids"] == [vid]
    assert drafts[0]["cover"] is not None

    # drafting again does not duplicate the entry
    again = (await client.post("/api/observations/draft", params={"day": date.today().isoformat()})).json()
    assert [o["id"] for o in again] == [drafts[0]["id"]]

    oid = drafts[0]["id"]
    r = await client.patch(f"/api/observations/{oid}", json={"status": "approved", "count": 2, "note": "para"})
    assert r.json()["status"] == "approved" and r.json()["count"] == 2

    stats = (await client.get("/api/stats")).json()
    assert stats["visits"] == 1
    assert stats["totals"][0] == {"species": str(species["Sitta europaea"]), "visits": 1}


async def test_manual_observation_and_days(client, token, app):
    await post(client, token, jpeg(blue=255))
    await app.state.worker.join()
    days = (await client.get("/api/days")).json()
    assert days[0]["visits"] == 1
    species = (await client.get("/api/species")).json()
    r = await client.post("/api/observations", json={
        "day": date.today().isoformat(), "species_id": species[0]["id"], "count": 3, "note": "w krzakach"})
    assert r.status_code == 201
    assert len((await client.get("/api/observations")).json()) == 1
    assert (await client.delete(f"/api/observations/{r.json()['id']}")).status_code == 204


async def test_delete_rejected_and_purge(app, client, token, settings):
    t0 = time.time() - 3600
    vids = []
    for i, img in enumerate([jpeg(blue=255), jpeg(blue=255), jpeg(bird=False)]):  # two with a bird, one empty
        r = await post(client, token, img, t0 + i * 300)
        vids.append(r.json()["visit_id"])
    await app.state.worker.join()
    keep, reject, empty = vids

    # a visit with a bird cannot be deleted
    assert (await client.delete(f"/api/visits/{keep}")).status_code == 409
    await client.patch(f"/api/visits/{reject}", json={"status": "rejected"})
    photo = (await client.get(f"/api/visits/{reject}")).json()["photos"][0]
    files = list(settings.photos_dir.rglob("*.jpg"))
    assert len(files) == 3

    assert (await client.delete(f"/api/visits/{reject}")).status_code == 204
    assert (await client.get(f"/api/visits/{reject}")).status_code == 404
    assert len(list(settings.photos_dir.rglob("*.jpg"))) == 2
    assert not any(f.name in photo["url"] for f in settings.photos_dir.rglob("*.jpg"))

    assert (await client.post("/api/visits/purge?status=confirmed")).status_code == 422
    r = await client.post("/api/visits/purge?status=empty,rejected")
    assert r.json() == {"visits": 1, "photos": 1}
    assert (await client.get(f"/api/visits/{empty}")).status_code == 404
    assert (await client.get(f"/api/visits/{keep}")).status_code == 200


async def test_species_have_latin_and_translations(client, token):
    sp = {s["latin"]: s for s in (await client.get("/api/species")).json()}
    assert sp["Sitta europaea"]["names"] == {"en": "Eurasian nuthatch", "pl": "kowalik"}
    assert sp["Aves"]["names"]["pl"] == "nieznany"
    assert sp["Columba livia"]["names"]["pl"] == "gołąb miejski"


def test_pigeon_classifier_labels_map_to_feral_pigeon(app):
    from sqlmodel import Session

    from app.services import species_label_map

    with Session(app.state.engine) as s:
        m = species_label_map(s)
    assert m["Columba livia domestica"] == m["Columba livia"]


async def test_bulk_status(app, client, token):
    t0 = time.time() - 3600
    vids = []
    for i, img in enumerate([jpeg(blue=255), jpeg(blue=255), jpeg(bird=False)]):
        vids.append((await post(client, token, img, t0 + i * 300)).json()["visit_id"])
    await app.state.worker.join()
    a, b, empty = vids

    assert (await client.post("/api/visits/bulk", json={"ids": [a], "status": "auto"})).status_code == 422
    r = await client.post("/api/visits/bulk", json={"ids": [a, b], "status": "rejected"})
    assert r.json() == {"updated": 2, "skipped": 0}
    assert {(await client.get(f"/api/visits/{v}")).json()["status"] for v in (a, b)} == {"rejected"}

    # confirming uses the suggested species; the empty visit has none
    r = await client.post("/api/visits/bulk", json={"ids": [a, empty], "status": "confirmed"})
    assert r.json() == {"updated": 1, "skipped": 1}
    v = (await client.get(f"/api/visits/{a}")).json()
    assert v["status"] == "confirmed" and v["confirmed_species_id"] == v["suggested_species_id"]
