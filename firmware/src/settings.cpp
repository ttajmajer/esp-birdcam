#include <Preferences.h>
#include "app.h"
#include "config.h"

Settings g_settings;
static const uint32_t SETTINGS_VERSION = 2;  // 2: separate detection and photo resolutions

void settingsLoad() {
  Preferences p;
  p.begin("birdcam", true);
  if (p.getUInt("ver", 0) == SETTINGS_VERSION && p.getBytesLength("s") == sizeof(Settings)) {
    p.getBytes("s", &g_settings, sizeof(Settings));
  }
  p.end();
}

void settingsSave() {
  Preferences p;
  p.begin("birdcam", false);
  p.putUInt("ver", SETTINGS_VERSION);
  p.putBytes("s", &g_settings, sizeof(Settings));
  p.end();
}

void settingsToJson(JsonObject o) {
  const Settings& s = g_settings;
  o["pixel_delta"] = s.pixel_delta;
  o["block_ratio"] = s.block_ratio;
  o["min_blocks"] = s.min_blocks;
  o["max_block_frac"] = s.max_block_frac;
  o["bg_alpha"] = s.bg_alpha;
  o["confirm_frames"] = s.confirm_frames;
  JsonArray roi = o["roi"].to<JsonArray>();
  roi.add(s.roi_x0); roi.add(s.roi_y0); roi.add(s.roi_x1); roi.add(s.roi_y1);
  o["burst_count"] = s.burst_count;
  o["burst_interval_ms"] = s.burst_interval_ms;
  o["cooldown_ms"] = s.cooldown_ms;
  o["max_photos_per_min"] = s.max_photos_per_min;
  o["pre_roll"] = s.pre_roll;
  o["detect_framesize"] = s.detect_framesize;
  o["photo_framesize"] = s.photo_framesize;
  o["switch_skip_frames"] = s.switch_skip_frames;
  o["jpeg_quality"] = s.jpeg_quality;
  o["hmirror"] = s.hmirror;
  o["vflip"] = s.vflip;
  o["night_brightness"] = s.night_brightness;
  o["upload_enabled"] = s.upload_enabled;
}

template <typename T>
static void take(JsonObjectConst o, const char* key, T& field, T lo, T hi) {
  if (!o[key].isNull()) field = constrain(o[key].as<T>(), lo, hi);
}

bool settingsFromJson(JsonObjectConst o) {
  Settings& s = g_settings;
  Settings before = s;
  take<uint8_t>(o, "pixel_delta", s.pixel_delta, 3, 120);
  take<float>(o, "block_ratio", s.block_ratio, 0.05f, 1.0f);
  take<uint8_t>(o, "min_blocks", s.min_blocks, 1, 100);
  take<float>(o, "max_block_frac", s.max_block_frac, 0.1f, 1.0f);
  take<float>(o, "bg_alpha", s.bg_alpha, 0.001f, 0.5f);
  take<uint8_t>(o, "confirm_frames", s.confirm_frames, 1, 10);
  JsonArrayConst roi = o["roi"];
  if (roi.size() == 4) {
    float x0 = constrain(roi[0].as<float>(), 0.f, 1.f), y0 = constrain(roi[1].as<float>(), 0.f, 1.f);
    float x1 = constrain(roi[2].as<float>(), 0.f, 1.f), y1 = constrain(roi[3].as<float>(), 0.f, 1.f);
    if (x1 > x0 && y1 > y0) { s.roi_x0 = x0; s.roi_y0 = y0; s.roi_x1 = x1; s.roi_y1 = y1; }
  }
  take<uint8_t>(o, "burst_count", s.burst_count, 1, 10);
  take<uint16_t>(o, "burst_interval_ms", s.burst_interval_ms, 100, 5000);
  take<uint16_t>(o, "cooldown_ms", s.cooldown_ms, 0, 60000);
  take<uint8_t>(o, "max_photos_per_min", s.max_photos_per_min, 1, 120);
  if (!o["pre_roll"].isNull()) s.pre_roll = o["pre_roll"].as<bool>();
  take<uint8_t>(o, "detect_framesize", s.detect_framesize, 5, 10);  // QVGA..XGA
  take<uint8_t>(o, "photo_framesize", s.photo_framesize, 5, 13);   // QVGA..UXGA
  take<uint8_t>(o, "switch_skip_frames", s.switch_skip_frames, 0, 10);
  take<uint8_t>(o, "jpeg_quality", s.jpeg_quality, 4, 40);
  if (!o["hmirror"].isNull()) s.hmirror = o["hmirror"].as<bool>();
  if (!o["vflip"].isNull()) s.vflip = o["vflip"].as<bool>();
  take<uint8_t>(o, "night_brightness", s.night_brightness, 0, 255);
  if (!o["upload_enabled"].isNull()) s.upload_enabled = o["upload_enabled"].as<bool>();
  settingsSave();
  return before.detect_framesize != s.detect_framesize || before.jpeg_quality != s.jpeg_quality ||
         before.hmirror != s.hmirror || before.vflip != s.vflip;
}
