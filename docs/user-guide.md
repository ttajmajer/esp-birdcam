# User guide

The gallery runs at `http://<server>:8077`. The language switch (EN/PL) is in the top right corner.
The choice is remembered by the browser; `?lang=en` or `?lang=pl` in the URL selects it too.

## How the camera works

When something moves in front of the feeder, the camera takes a burst of 4 photos and sends them to
the server. The server checks whether there is a bird in each photo and which species it is.
Photos taken less than 45 seconds apart form one **visit**. A visit that lasts longer simply gets more
photos.

At night (when the image is too dark) the camera does not take photos.

## Visits

The main view. Each card is one visit, with the best photo, the species and the time.

Visit statuses:

| Status | Meaning |
|---|---|
| analyzing… | the server is still processing the photos |
| recognized | the species was recognized with confidence of at least 60% |
| needs review | the model is not sure; check the species |
| confirmed | you confirmed the species |
| rejected | you rejected the visit (not a bird, or useless photos) |
| empty frame | the detector found no bird in any photo (wind, light, a cat…) |

Filters at the top: day, status and species. "With birds" hides empty and rejected visits.

### Checking a visit

Click a card to open the visit:
- the photo strip at the bottom switches between the photos (or use the ← → keys);
- the yellow box shows where the detector found a bird ("detection boxes" toggles it);
- "This photo" lists the top species suggestions for the selected photo with their confidence;
- **Visit species**: pick the species (the suggestion is preselected) and press **Confirm**;
- **Reject**: not a bird, or the photos are useless;
- **Undo** returns a confirmed or rejected visit to review;
- the note is saved with the visit;
- **Delete** (empty and rejected visits only) removes the visit and its photo files.

Some species cannot be recognized by the model (willow tit, crested tit, lesser spotted woodpecker).
Pick them by hand from the list.

### Many visits at once

Tick the checkbox in a card's corner (or Ctrl-click the card) to start selecting. While something is
selected, a click on a card selects it instead of opening it; Shift-click selects a range, the checkbox
next to a day selects the whole day, and "Select all" selects the whole list. The bar at the bottom
then **Rejects** the selected visits, **Confirms** them with their suggested species (visits without a
suggestion are skipped) or **Undoes** them back to review. Esc clears the selection.

### Cleaning up false triggers

Choose the **empty and rejected** filter. **Delete all** removes all those visits with their photos
(or only those from the selected day). Empty frames are also deleted automatically after 7 days.
Visits with birds are never deleted automatically.

Many empty visits mean the camera reacts to something other than birds: see
[tuning.md](tuning.md).

## Gallery

All photos, grouped by day, newest first. Filter by day and species; "show empty frames" also shows
photos without a bird (dimmed). Click a photo to open its visit.

## Journal

The observation journal: per day, which species visited the feeder and how many birds at once.

- Pick a day and press **Draft from visits**. For each species with a confirmed or recognized visit
  that day, a draft entry appears with the largest number of birds seen at once and links to the visits.
- Check the drafts: **Edit** (species, number of birds, note), then **Approve**. Drafting the same day again only links new visits to an approved entry; its number of
  birds and note stay as you set them.
- Add observations the camera missed with "add manually…", the number of birds and **Add**.
- **Delete** removes an entry (the visits and photos stay).

## Statistics

For the last 7, 30, 90 or 365 days: the number of bird visits, the number of species, the busiest hour,
visits per species and visits per hour of the day. "Table" shows the numbers as a table.
Visits that are not confirmed or recognized count as "unidentified".

## Camera

Appears after the camera sends its first photo.

- **Preview**: a live stream from the camera, for framing and focus. It comes straight from the camera,
  so it works only where your browser can reach the camera's address. Stop it when done: it slows
  the camera down.
- **Status**: uptime, Wi-Fi signal, frames per second, how many blocks of the image are "moving" now,
  brightness, the number of triggers and photos, upload statistics.
- **Settings**: motion detection, burst and camera parameters. **Save to camera** stores them on the
  camera, so they survive a restart. What each setting does and how to tune them:
  [tuning.md](tuning.md).

The most useful setting is the **analysis region**: limit detection to the feeder, e.g.
`0.2, 0.3, 0.8, 1` (x0, y0, x1, y1 as fractions of the frame) ignores the top and the sides, where
branches and sky move.

## Several cameras

Each camera needs its own token: run `tools/setup.py --name <name>` with that camera connected, or
`docker exec birdcam python -m app.cli token <name>` on the server and put the token in that camera's
`firmware/include/secrets.h`. The camera tab then has a camera selector.

## Backup

Everything (database and photos) is in the server's data directory: `deploy/data` (or `~/birdcam/data`
when deployed with `tools/deploy.sh`). Back up that directory.
