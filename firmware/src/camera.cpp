#include "app.h"
#include "config.h"

bool cameraBegin() {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer = LEDC_TIMER_0;
  c.pin_d0 = Y2_GPIO_NUM; c.pin_d1 = Y3_GPIO_NUM; c.pin_d2 = Y4_GPIO_NUM; c.pin_d3 = Y5_GPIO_NUM;
  c.pin_d4 = Y6_GPIO_NUM; c.pin_d5 = Y7_GPIO_NUM; c.pin_d6 = Y8_GPIO_NUM; c.pin_d7 = Y9_GPIO_NUM;
  c.pin_xclk = XCLK_GPIO_NUM; c.pin_pclk = PCLK_GPIO_NUM;
  c.pin_vsync = VSYNC_GPIO_NUM; c.pin_href = HREF_GPIO_NUM;
  c.pin_sccb_sda = SIOD_GPIO_NUM; c.pin_sccb_scl = SIOC_GPIO_NUM;
  c.pin_pwdn = PWDN_GPIO_NUM; c.pin_reset = RESET_GPIO_NUM;
  c.xclk_freq_hz = 20000000;
  c.pixel_format = PIXFORMAT_JPEG;
  // allocate buffers for the largest frame so a resolution change does not need a re-init
  c.frame_size = FRAMESIZE_UXGA;
  c.jpeg_quality = g_settings.jpeg_quality;
  c.fb_count = 2;
  c.fb_location = CAMERA_FB_IN_PSRAM;
  c.grab_mode = CAMERA_GRAB_LATEST;

  if (!psramFound()) {
    Serial.println("[cam] no PSRAM: is this an ESP32-CAM with 4 MB PSRAM?");
    return false;
  }
  esp_err_t err = esp_camera_init(&c);
  if (err != ESP_OK) {
    Serial.printf("[cam] esp_camera_init: 0x%x\n", err);
    return false;
  }
  sensor_t* s = esp_camera_sensor_get();
  // settings suited to outdoor photos
  s->set_whitebal(s, 1);
  s->set_awb_gain(s, 1);
  s->set_exposure_ctrl(s, 1);
  s->set_aec2(s, 1);
  s->set_gain_ctrl(s, 1);
  s->set_lenc(s, 1);
  s->set_bpc(s, 1);
  s->set_wpc(s, 1);
  cameraApplySettings();
  return true;
}

static uint8_t currentFramesize = 255;

static void skipFrames(uint8_t n) {
  for (uint8_t i = 0; i < n; i++) {
    camera_fb_t* fb = esp_camera_fb_get();
    if (fb) esp_camera_fb_return(fb);
  }
}

uint32_t cameraSetFramesize(uint8_t framesize) {
  if (framesize == currentFramesize) return 0;
  sensor_t* s = esp_camera_sensor_get();
  if (!s) return 0;
  const uint32_t t0 = millis();
  s->set_framesize(s, (framesize_t)framesize);
  currentFramesize = framesize;
  // the first frames after a sensor mode change can be corrupt
  skipFrames(g_settings.switch_skip_frames);
  // Auto exposure takes a few frames to adapt to the new mode (OV2640: VGA uses binning, UXGA starts
  // about 2x darker). JPEG size grows with brightness, so wait until three consecutive frames have
  // a similar size (±8%), at most MAX_SETTLE frames.
  static const int MAX_SETTLE = 10;
  size_t prev = 0;
  int stable = 0;
  for (int i = 0; i < MAX_SETTLE && stable < 2; i++) {
    camera_fb_t* fb = esp_camera_fb_get();
    if (!fb) continue;
    const size_t len = fb->len;
    esp_camera_fb_return(fb);
    stable = (prev && len > prev * 92 / 100 && len < prev * 108 / 100) ? stable + 1 : 0;
    prev = len;
  }
  return millis() - t0;
}

void cameraApplySettings() {
  sensor_t* s = esp_camera_sensor_get();
  if (!s) return;
  s->set_quality(s, g_settings.jpeg_quality);
  s->set_hmirror(s, g_settings.hmirror);
  s->set_vflip(s, g_settings.vflip);
  currentFramesize = 255;  // force the update
  cameraSetFramesize(g_settings.detect_framesize);
  motionReset();
}

const char* cameraSensorName() {
  sensor_t* s = esp_camera_sensor_get();
  if (!s) return "none";
  switch (s->id.PID) {
    case OV2640_PID: return "OV2640 (2 MP, max 1600x1200)";
    case OV3660_PID: return "OV3660 (3 MP, max 2048x1536)";
    case OV5640_PID: return "OV5640 (5 MP, max 2592x1944)";
    case OV7725_PID: return "OV7725 (VGA)";
    default: return "unknown";
  }
}
