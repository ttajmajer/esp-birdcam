// birdcam: ESP32-CAM at a bird feeder. Loop: frame -> motion analysis -> photo burst -> upload queue.
#include <ArduinoOTA.h>
#include <ESPmDNS.h>
#include <WiFi.h>
#include <sys/time.h>
#include "app.h"
#include "config.h"
#include "secrets.h"

LoopStats g_stats;

static uint8_t* prevJpg = nullptr;  // frame before the trigger (pre-roll)
static size_t prevLen = 0, prevCap = 0;
static double prevTs = 0;
static uint8_t motionStreak = 0;
static uint32_t cooldownUntil = 0;
static uint32_t rateWindowStart = 0, rateCount = 0;
static uint32_t fpsWindowStart = 0, fpsFrames = 0;
static uint32_t camFailures = 0;
static uint32_t wifiLostAt = 0;

double nowEpoch() {
  timeval tv;
  gettimeofday(&tv, nullptr);
  return tv.tv_sec + tv.tv_usec / 1e6;
}

static void keepAsPrev(const camera_fb_t* fb, double ts) {
  if (!g_settings.pre_roll) return;
  if (fb->len > prevCap) {
    uint8_t* nb = (uint8_t*)ps_realloc(prevJpg, fb->len);
    if (!nb) { prevLen = 0; return; }
    prevJpg = nb;
    prevCap = fb->len;
  }
  memcpy(prevJpg, fb->buf, fb->len);
  prevLen = fb->len;
  prevTs = ts;
}

static bool rateAllows(uint8_t photos) {
  if (millis() - rateWindowStart > 60000) {
    rateWindowStart = millis();
    rateCount = 0;
  }
  return rateCount + photos <= g_settings.max_photos_per_min;
}

static void runBurst(camera_fb_t* fb, double ts, const MotionResult& m) {
  g_stats.triggers++;
  g_stats.last_trigger_ms = millis();
  char event[20];
  snprintf(event, sizeof(event), "%08lx-%lu", (unsigned long)esp_random(), (unsigned long)g_stats.triggers);
  const float score = m.changed_blocks;
  digitalWrite(RED_LED_GPIO, LOW);

  uint8_t seq = 0;
  if (g_settings.pre_roll && prevLen > 0 && ts - prevTs < 2.0) {
    uploaderEnqueue(prevJpg, prevLen, event, seq++, score, prevTs);
  }
  // the trigger frame is low resolution: include it only when both resolutions are equal
  const bool switchRes = g_settings.photo_framesize != g_settings.detect_framesize;
  if (!switchRes) uploaderEnqueue(fb->buf, fb->len, event, seq++, score, ts);
  esp_camera_fb_return(fb);

  if (switchRes) g_stats.switch_up_ms = cameraSetFramesize(g_settings.photo_framesize);
  const uint8_t shots = switchRes ? g_settings.burst_count : g_settings.burst_count - 1;
  for (uint8_t i = 0; i < shots; i++) {
    if (i > 0 || !switchRes) delay(g_settings.burst_interval_ms);
    camera_fb_t* f = esp_camera_fb_get();
    if (!f) continue;
    webuiPublishFrame(f->buf, f->len);
    uploaderEnqueue(f->buf, f->len, event, seq++, score, nowEpoch());
    esp_camera_fb_return(f);
  }
  if (switchRes) {
    g_stats.switch_down_ms = cameraSetFramesize(g_settings.detect_framesize);
    // exposure still drifts after returning to VGA: without this the frames differ from the background
    // and trigger another burst, which switches the mode again (a loop of empty bursts)
    motionRelearn();
  }
  g_stats.photos += seq;
  rateCount += seq;
  prevLen = 0;
  digitalWrite(RED_LED_GPIO, HIGH);
  Serial.printf("[motion] burst %s: %u photos (blocks %u/%u, brightness %u, switch %lu+%lu ms)\n", event, seq,
                m.changed_blocks, m.roi_blocks, m.brightness, (unsigned long)g_stats.switch_up_ms,
                (unsigned long)g_stats.switch_down_ms);
}

static void scanWifi() {
  int n = WiFi.scanNetworks();
  Serial.printf("[wifi] visible 2.4 GHz networks: %d\n", n);
  for (int i = 0; i < n; i++) {
    Serial.printf("[wifi]   %-32s RSSI %4d  channel %2d  auth %d%s\n", WiFi.SSID(i).c_str(), WiFi.RSSI(i),
                  WiFi.channel(i), WiFi.encryptionType(i), WiFi.SSID(i) == WIFI_SSID ? "  <- ours" : "");
  }
  WiFi.scanDelete();
}

static void connectWifi() {
  WiFi.onEvent([](WiFiEvent_t, WiFiEventInfo_t info) {
    Serial.printf("[wifi] disconnected, reason %u\n", info.wifi_sta_disconnected.reason);
  }, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  WiFi.mode(WIFI_STA);
  WiFi.setHostname(DEVICE_HOSTNAME);
  WiFi.setSleep(false);  // lower upload latency; we run on mains power
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("[wifi] connecting");
  for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) {
    delay(500);
    Serial.print('.');
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("[wifi] %s, RSSI %d dBm\n", WiFi.localIP().toString().c_str(), WiFi.RSSI());
  } else {
    Serial.printf("[wifi] not connected (status %d), retrying in the background\n", WiFi.status());
    scanWifi();
    WiFi.begin(WIFI_SSID, WIFI_PASS);
  }
}

void setup() {
  Serial.begin(115200);
  Serial.println("\n[birdcam] start");
  pinMode(FLASH_LED_GPIO, OUTPUT);
  digitalWrite(FLASH_LED_GPIO, LOW);
  pinMode(RED_LED_GPIO, OUTPUT);
  digitalWrite(RED_LED_GPIO, HIGH);

  settingsLoad();
  if (!cameraBegin() || !motionBegin()) {
    Serial.println("[birdcam] camera failed to start, restarting in 5 s");
    delay(5000);
    ESP.restart();
  }
  connectWifi();
  configTzTime(TZ_INFO, "pool.ntp.org", "time.google.com");

  if (MDNS.begin(DEVICE_HOSTNAME)) MDNS.addService("http", "tcp", 80);
  ArduinoOTA.setHostname(DEVICE_HOSTNAME);
  ArduinoOTA.setPassword(OTA_PASSWORD);
  ArduinoOTA.onStart([]() { Serial.println("[ota] start"); });
  ArduinoOTA.onError([](ota_error_t e) { Serial.printf("[ota] error %u\n", e); });
  ArduinoOTA.begin();

  Serial.printf("[cam] sensor: %s\n", cameraSensorName());
  if (!uploaderBegin()) Serial.println("[up] failed to start the upload queue");
  webuiBegin();
  Serial.printf("[birdcam] ready, free PSRAM: %u B\n", ESP.getFreePsram());
}

void loop() {
  ArduinoOTA.handle();
  if (webuiTakeCameraDirty()) cameraApplySettings();

  if (WiFi.status() != WL_CONNECTED) {
    if (!wifiLostAt) wifiLostAt = millis();
    if (millis() - wifiLostAt > 60000) {
      WiFi.reconnect();
      wifiLostAt = millis();
    }
  } else {
    wifiLostAt = 0;
  }

  camera_fb_t* fb = esp_camera_fb_get();
  if (!fb) {
    if (++camFailures > 20) ESP.restart();
    delay(100);
    return;
  }
  camFailures = 0;
  const double ts = nowEpoch();
  g_stats.frames++;
  fpsFrames++;
  if (millis() - fpsWindowStart >= 5000) {
    g_stats.fps = fpsFrames * 1000.0f / (millis() - fpsWindowStart);
    fpsWindowStart = millis();
    fpsFrames = 0;
  }
  webuiPublishFrame(fb->buf, fb->len);

  MotionResult m;
  const uint32_t t0 = millis();
  const bool ok = motionAnalyze(fb->buf, fb->len, fb->width, fb->height, m);
  g_stats.analyze_ms = millis() - t0;
  if (ok) {
    g_stats.last = m;
    g_stats.night = m.brightness < g_settings.night_brightness;
  }

  const bool moving = ok && !m.warming_up && !m.global_change && !g_stats.night &&
                      m.changed_blocks >= g_settings.min_blocks;
  motionStreak = moving ? motionStreak + 1 : 0;

  const uint8_t burstSize = g_settings.burst_count + (g_settings.pre_roll ? 1 : 0);  // upper bound
  if (motionStreak >= g_settings.confirm_frames && millis() >= cooldownUntil && g_settings.upload_enabled &&
      rateAllows(burstSize)) {
    runBurst(fb, ts, m);  // returns fb
    motionStreak = 0;
    cooldownUntil = millis() + g_settings.cooldown_ms;
  } else {
    keepAsPrev(fb, ts);
    esp_camera_fb_return(fb);
  }

  if (g_stats.night) delay(1000);  // less often at night
}
