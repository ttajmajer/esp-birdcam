#pragma once
#include <Arduino.h>
#include <ArduinoJson.h>
#include "esp_camera.h"

// --- settings.cpp ---
void settingsToJson(JsonObject o);
// returns true when sensor parameters changed (they must be applied)
bool settingsFromJson(JsonObjectConst o);

// --- camera.cpp ---
bool cameraBegin();
void cameraApplySettings();
// switches the resolution and drops transitional frames; returns the time in ms
uint32_t cameraSetFramesize(uint8_t framesize);
const char* cameraSensorName();

// --- motion.cpp ---
struct MotionResult {
  uint16_t changed_blocks = 0;
  uint16_t roi_blocks = 0;
  uint8_t brightness = 0;
  bool global_change = false;
  bool warming_up = true;
};
bool motionBegin();
// analyze a JPEG frame (decoded at 1/8 scale)
bool motionAnalyze(const uint8_t* jpg, size_t len, int width, int height, MotionResult& out);
void motionReset();
// after a camera mode change: keep the background but relearn it fast until exposure settles
void motionRelearn();
// diagnostics: analysis image and background side by side (grayscale, 2w x h); returns bytes or 0
size_t motionDebugImage(uint8_t* out, size_t cap, int* w, int* h);

// --- uploader.cpp ---
struct UploadStats {
  uint32_t sent = 0, failed = 0, dropped = 0;
  int last_http = 0;
  uint8_t queued = 0;
};
bool uploaderBegin();
// copies the JPEG into the queue (PSRAM); false = queue full (oldest dropped)
bool uploaderEnqueue(const uint8_t* jpg, size_t len, const char* event_id, uint8_t seq, float score, double ts);
UploadStats uploaderStats();

// --- webui.cpp ---
void webuiBegin();
// shares the current frame with the MJPEG stream and /capture (only while someone is watching)
void webuiPublishFrame(const uint8_t* jpg, size_t len);
bool webuiWantsFrames();
// true when /config changed sensor parameters (applied by the main loop)
bool webuiTakeCameraDirty();

// --- main loop statistics (main.cpp) ---
struct LoopStats {
  uint32_t frames = 0;
  uint32_t triggers = 0;
  uint32_t photos = 0;
  float fps = 0;
  uint32_t analyze_ms = 0;
  MotionResult last;
  bool night = false;
  uint32_t last_trigger_ms = 0;
  uint32_t switch_up_ms = 0;    // switch to the photo resolution
  uint32_t switch_down_ms = 0;  // switch back to the detection resolution
};
extern LoopStats g_stats;
double nowEpoch();
