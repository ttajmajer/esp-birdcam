# Tuning motion detection

Change the parameters in the gallery's **Camera** tab, or with `POST http://birdcam.local/config`
and a JSON body. The camera stores them in NVS, so they survive a restart.

| Parameter | Default | When to change it |
|---|---|---|
| `pixel_delta` | 22 | Many empty triggers (noise, wind): raise to 30–40. Small, distant birds missed: lower it. |
| `min_blocks` | 2 | The bird takes up a large part of the frame: 3–4 reduces false triggers. |
| `block_ratio` | 0.30 | Fraction of a block's pixels that must change. The analysis image is scaled down 8×; a block is 4×4 px at VGA (20×15 grid) and 8×8 px at XGA. |
| `bg_alpha` | 0.05 | Background learning rate (about 2 s at 9 fps). Higher absorbs slow light changes faster. |
| `max_block_frac` | 0.60 | A change over a larger part of the region is light or exposure, not a bird. |
| `confirm_frames` | 2 | Motion must last this many consecutive frames. 1 = faster, more mistakes. |
| `roi` | 0,0,1,1 | Limit analysis to the feeder area, e.g. `0.2,0.3,0.8,1`, to skip branches and sky. |
| `burst_count`, `burst_interval_ms` | 4, 350 | Burst length. |
| `cooldown_ms` | 4000 | Pause between bursts. If the bird is still in the frame, the next burst joins the same visit. |
| `max_photos_per_min` | 30 | Safety limit for a windy day. |
| `night_brightness` | 18 | Below this brightness the camera does not analyze the image. |
| `detect_framesize` | VGA 640×480 | Resolution used for motion tracking. Lower = more frames per second. |
| `photo_framesize` | UXGA 1600×1200 | Resolution of the burst photos. Equal to the detection resolution = no switching. |
| `switch_skip_frames` | 2 | Frames dropped right after a switch. Then the camera waits for the exposure to settle (JPEG size of three consecutive frames within ±8%, at most 10 frames). |

## Resolution switching

Measured on an OV2640 indoors:
- analyzing a VGA frame takes about 50–60 ms, and the camera runs at about 9–12 fps;
- switching to UXGA takes 0.5–0.9 s, and switching back to VGA about 0.4–0.5 s.

Switching up takes the longest because auto exposure needs a few frames to adapt to the new mode.
Without waiting for it, the first photo of a burst was several times darker. The frame that triggered
the burst is low resolution and is not uploaded. You can include it with the `pre_roll` option.

After each burst the detector relearns the background (about 2 s) until the brightness returns to the
pre-burst level. Without this, exposure swings after returning to VGA triggered another burst, and the
camera got stuck in a loop of empty bursts. A block that stays changed for more than 20 s (a shadow, a
moved object) becomes part of the background.

## Diagnostics

`http://birdcam.local/motion.pgm` (or the camera's IP) returns what the detector sees: the current
frame at 1/8 scale on the left and the background on the right. Both should be smooth and similar.
A grainy image means a decoding problem. Early versions decoded with `jpg2rgb565`, which produced
salt-and-pepper noise and thousands of empty photos.

## Tuning procedure

1. Open the preview and watch the number of moving blocks in the status panel with an empty feeder.
   It should be 0–1.
2. Raise `pixel_delta` until the empty scene stops triggering for several minutes, including in wind
   and with passing clouds.
3. Check with your hand (or a bird) that triggering still works.
4. After a day, the "empty and rejected" filter in the **Visits** tab shows how many
   bursts were false. You can delete them all from there.
