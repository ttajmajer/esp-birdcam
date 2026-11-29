// Motion detection: the JPEG frame is decoded at 1/8 scale (cheapest decode: DC coefficients only),
// converted to grayscale and compared block by block with a running-average background, corrected
// for global brightness.
// A block is 8x8 px of the analysis image at width >= 128 (XGA -> 128x96) and 4x4 below that
// (VGA -> 80x60), so the block grid is similar regardless of the detection resolution.
//
// The background learns everywhere at bg_alpha (including where something changed): we detect an
// arrival, i.e. a sudden change, while slow exposure and white balance drift is absorbed in ~2 s.
// Learning changed blocks more slowly left drift residue for many seconds and caused runs of empty
// bursts. A block changed for longer than STALE_MS is a new state of the scene (a shadow, a moved
// object): it is learned quickly and does not count as motion.
// During warm-up (start, resolution change, return from a burst) the analysis waits until the frame
// brightness stops changing, because OV2640 auto exposure takes a few seconds to adapt.
#include "app.h"
#include "config.h"
#include "esp_jpg_decode.h"

static const int MAX_W = 1600 / 8, MAX_H = 1200 / 8;  // UXGA / 8
static const int MAX_BLOCKS = (MAX_W / 4) * (MAX_H / 4);
static const int WARMUP_FRAMES = 10;
static const int RELEARN_FRAMES = 20;  // after a burst: about 2 s, white balance settles slower than exposure
static const int WARMUP_MAX_FRAMES = 80;      // warm-up cap for flickering light
static const int STABLE_WINDOW = 5;           // compare brightness with the frame this many frames back
static const float WARMUP_STABLE_DELTA = 2.0f;  // ...and the difference must be below this
static const float TARGET_DELTA = 4.0f;         // allowed deviation from the pre-burst brightness
static const uint32_t STALE_MS = 20000;

static uint8_t* gray = nullptr;  // MAX_W*MAX_H
static float* bg = nullptr;      // background
static uint32_t* blockSince = nullptr;  // since when the block has been changed (0 = not changed)
static float* blockAlpha = nullptr;     // learning rate of the block in the current frame
static int cur_w = 0, cur_h = 0;
static int warmup = WARMUP_FRAMES;
static int warmupTotal = 0;
static float meanHist[STABLE_WINDOW];
static int meanCount = 0;
static float targetMean = -1;  // scene brightness before the switch (-1 = unknown)
static float lastStableMean = -1;

struct DecodeCtx {
  const uint8_t* src;
  size_t len;
  int w, h;
  uint32_t sum;
};

static size_t jpgRead(void* arg, size_t index, uint8_t* buf, size_t len) {
  DecodeCtx* c = (DecodeCtx*)arg;
  if (index >= c->len) return 0;
  if (index + len > c->len) len = c->len - index;
  if (buf) memcpy(buf, c->src + index, len);
  return len;
}

// the decoder outputs RGB888 rectangles (at 1/8 scale: one pixel per 8x8 JPEG block)
static bool grayWrite(void* arg, uint16_t x, uint16_t y, uint16_t w, uint16_t h, uint8_t* data) {
  DecodeCtx* c = (DecodeCtx*)arg;
  if (!data) return true;  // start/end of the image
  for (int iy = 0; iy < h; iy++) {
    const int gy = y + iy;
    if (gy >= c->h) break;
    for (int ix = 0; ix < w; ix++) {
      const int gx = x + ix;
      if (gx >= c->w) continue;
      const uint8_t* p = data + 3 * (iy * w + ix);
      const uint8_t v = (uint8_t)((p[0] * 77 + p[1] * 150 + p[2] * 29) >> 8);
      gray[gy * c->w + gx] = v;
      c->sum += v;
    }
  }
  return true;
}

bool motionBegin() {
  gray = (uint8_t*)ps_malloc(MAX_W * MAX_H);
  bg = (float*)ps_malloc(MAX_W * MAX_H * sizeof(float));
  blockSince = (uint32_t*)ps_calloc(MAX_BLOCKS, sizeof(uint32_t));
  blockAlpha = (float*)ps_malloc(MAX_BLOCKS * sizeof(float));
  return gray && bg && blockSince && blockAlpha;
}

void motionRelearn() {
  warmup = RELEARN_FRAMES;
  warmupTotal = 0;
  meanCount = 0;
  targetMean = lastStableMean;
}

void motionReset() {
  cur_w = cur_h = 0;
  lastStableMean = -1;
  motionRelearn();
  warmup = WARMUP_FRAMES;
}

bool motionAnalyze(const uint8_t* jpg, size_t len, int width, int height, MotionResult& out) {
  const int w = width / 8, h = height / 8;
  const int BLOCK = w >= 128 ? 8 : 4;
  if (w > MAX_W || h > MAX_H || w < BLOCK || h < BLOCK) return false;
  // decode straight to grayscale (jpg2rgb565 produced salt-and-pepper noise that changed between
  // frames and caused constant false triggers)
  DecodeCtx ctx{jpg, len, w, h, 0};
  if (esp_jpg_decode(len, JPG_SCALE_8X, jpgRead, grayWrite, &ctx) != ESP_OK) return false;
  const int n = w * h;
  const uint32_t sum = ctx.sum;
  const float mean = (float)sum / n;
  out.brightness = (uint8_t)mean;

  const int bw = w / BLOCK, bh = h / BLOCK;
  if (w != cur_w || h != cur_h) {  // first frame or a resolution change
    cur_w = w; cur_h = h;
    for (int i = 0; i < n; i++) bg[i] = gray[i];
    motionRelearn();
    warmup = WARMUP_FRAMES;
  }

  // Warm-up lasts while brightness drifts (auto exposure settles slowly, ~1 level per frame) or has not
  // returned to the pre-burst level; at most WARMUP_MAX_FRAMES.
  const float older = meanCount >= STABLE_WINDOW ? meanHist[meanCount % STABLE_WINDOW] : -1;
  meanHist[meanCount % STABLE_WINDOW] = mean;
  meanCount++;
  if (warmup > 0) {
    warmupTotal++;
    const bool drifting = older < 0 || fabsf(mean - older) > WARMUP_STABLE_DELTA;
    const bool offTarget = targetMean >= 0 && fabsf(mean - targetMean) > TARGET_DELTA;
    if ((drifting || offTarget) && warmupTotal < WARMUP_MAX_FRAMES) warmup = max(warmup, 2);
  }
  const bool warming = warmup > 0;
  if (!warming) lastStableMean = mean;

  // brightness correction: compare shape, not level (clouds, auto exposure)
  double bg_sum = 0;
  for (int i = 0; i < n; i++) bg_sum += bg[i];
  const float shift = mean - (float)(bg_sum / n);

  const Settings& s = g_settings;
  const int bx0 = (int)(s.roi_x0 * bw), bx1 = max(bx0 + 1, (int)ceilf(s.roi_x1 * bw));
  const int by0 = (int)(s.roi_y0 * bh), by1 = max(by0 + 1, (int)ceilf(s.roi_y1 * bh));
  const int need = (int)(s.block_ratio * BLOCK * BLOCK);
  const uint32_t now = millis();

  // pass 1: change in every block (whole frame, the background learns everywhere), counted in the ROI
  uint16_t changed = 0, roi = 0;
  for (int by = 0; by < bh; by++) {
    for (int bx = 0; bx < bw; bx++) {
      int cnt = 0;
      for (int y = by * BLOCK; y < (by + 1) * BLOCK; y++) {
        const int row = y * w;
        for (int x = bx * BLOCK; x < (bx + 1) * BLOCK; x++) {
          float d = fabsf(gray[row + x] - (bg[row + x] + shift));
          if (d > s.pixel_delta) cnt++;
        }
      }
      const int b = by * bw + bx;
      bool isChanged = cnt >= need;
      bool stale = false;
      if (isChanged && !warming) {
        if (!blockSince[b]) blockSince[b] = now | 1;
        stale = now - blockSince[b] > STALE_MS;
      } else {
        blockSince[b] = 0;
      }
      // during warm-up background = current frame, so no exposure/white balance lag remains afterwards
      blockAlpha[b] = warming ? 1.0f : stale ? 0.5f : s.bg_alpha;
      const bool inRoi = bx >= bx0 && bx < bx1 && by >= by0 && by < by1;
      if (inRoi) {
        roi++;
        if (isChanged && !stale) changed++;
      }
    }
  }

  out.changed_blocks = changed;
  out.roi_blocks = roi;
  out.global_change = roi > 0 && changed > s.max_block_frac * roi;
  out.warming_up = warming;

  // pass 2: background learning; fast across the whole frame on a global (lighting) change
  for (int y = 0; y < h; y++) {
    const int by = y / BLOCK;
    for (int x = 0; x < w; x++) {
      const int bx = x / BLOCK;
      float a = (bx < bw && by < bh) ? blockAlpha[by * bw + bx] : s.bg_alpha;
      if (out.global_change && a < 0.5f) a = 0.5f;
      const int i = y * w + x;
      bg[i] += a * (gray[i] - bg[i]);
    }
  }
  if (warmup > 0) warmup--;
  return true;
}

size_t motionDebugImage(uint8_t* out, size_t cap, int* w, int* h) {
  if (!cur_w || !cur_h || (size_t)(2 * cur_w * cur_h) > cap) return 0;
  for (int y = 0; y < cur_h; y++) {
    for (int x = 0; x < cur_w; x++) {
      out[y * 2 * cur_w + x] = gray[y * cur_w + x];
      out[y * 2 * cur_w + cur_w + x] = (uint8_t)constrain(bg[y * cur_w + x], 0.f, 255.f);
    }
  }
  *w = 2 * cur_w;
  *h = cur_h;
  return 2 * cur_w * cur_h;
}
