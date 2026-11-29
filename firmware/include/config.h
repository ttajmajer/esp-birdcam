#pragma once
#include <Arduino.h>

// --- AI-Thinker ESP32-CAM pins ---
#define PWDN_GPIO_NUM 32
#define RESET_GPIO_NUM -1
#define XCLK_GPIO_NUM 0
#define SIOD_GPIO_NUM 26
#define SIOC_GPIO_NUM 27
#define Y9_GPIO_NUM 35
#define Y8_GPIO_NUM 34
#define Y7_GPIO_NUM 39
#define Y6_GPIO_NUM 36
#define Y5_GPIO_NUM 21
#define Y4_GPIO_NUM 19
#define Y3_GPIO_NUM 18
#define Y2_GPIO_NUM 5
#define VSYNC_GPIO_NUM 25
#define HREF_GPIO_NUM 23
#define PCLK_GPIO_NUM 22
#define FLASH_LED_GPIO 4
#define RED_LED_GPIO 33  // inverted logic: LOW = on

// time zone (POSIX TZ string): Central Europe CET/CEST; change it for your location
#define TZ_INFO "CET-1CEST,M3.5.0,M10.5.0/3"

// Settings tuned at runtime (/config panel), stored in NVS.
struct Settings {
  // motion detection (analysis image: frame scaled down 8x, 8x8 px blocks, 4x4 at VGA and below)
  uint8_t pixel_delta = 22;      // pixel brightness difference counted as a change
  float block_ratio = 0.30f;     // fraction of changed pixels that makes a block "moving"
  uint8_t min_blocks = 2;        // this many moving blocks trigger a burst
  float max_block_frac = 0.60f;  // more = global change (light, exposure), ignored
  float bg_alpha = 0.05f;        // background learning rate
  uint8_t confirm_frames = 2;    // motion must last this many consecutive frames
  // analysis region (ROI) as fractions of the frame
  float roi_x0 = 0.0f, roi_y0 = 0.0f, roi_x1 = 1.0f, roi_y1 = 1.0f;
  // photo burst
  uint8_t burst_count = 4;
  uint16_t burst_interval_ms = 350;
  uint16_t cooldown_ms = 4000;   // pause after a burst; motion after it = another burst of the same visit
  uint8_t max_photos_per_min = 30;
  bool pre_roll = false;         // include the frame before the trigger (at detection resolution)
  // camera: detection at low resolution, photo burst at high resolution
  // framesize_t: 5 = QVGA 320x240, 8 = VGA 640x480, 9 = SVGA, 10 = XGA, 12 = SXGA, 13 = UXGA 1600x1200
  uint8_t detect_framesize = 8;
  uint8_t photo_framesize = 13;
  uint8_t switch_skip_frames = 2; // frames dropped after a resolution change (exposure, corrupt)
  uint8_t jpeg_quality = 10;     // 0-63, lower = better
  bool hmirror = false;
  bool vflip = false;
  // night mode: mean analysis brightness below the threshold = no analysis
  uint8_t night_brightness = 18;
  bool upload_enabled = true;
};

extern Settings g_settings;
void settingsLoad();
void settingsSave();
