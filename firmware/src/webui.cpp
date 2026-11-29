// Camera panel: port 80 (/status, /config, /capture, /motion.pgm), port 81 (/stream MJPEG for framing).
// Only the main loop reads the camera; here we get frame copies via webuiPublishFrame().
#include <WiFi.h>
#include "app.h"
#include "config.h"
#include <memory>
#include "esp_http_server.h"

static SemaphoreHandle_t frameMux;
static uint8_t* frameBuf = nullptr;
static size_t frameLen = 0, frameCap = 0;
static volatile uint32_t frameSeq = 0;
static volatile int streamClients = 0;
static volatile uint32_t captureWantedUntil = 0;

bool webuiWantsFrames() { return streamClients > 0 || millis() < captureWantedUntil; }

void webuiPublishFrame(const uint8_t* jpg, size_t len) {
  if (!webuiWantsFrames()) return;
  if (xSemaphoreTake(frameMux, pdMS_TO_TICKS(50)) != pdTRUE) return;
  if (len > frameCap) {
    uint8_t* nb = (uint8_t*)ps_realloc(frameBuf, len);
    if (!nb) { xSemaphoreGive(frameMux); return; }
    frameBuf = nb;
    frameCap = len;
  }
  memcpy(frameBuf, jpg, len);
  frameLen = len;
  frameSeq++;
  xSemaphoreGive(frameMux);
}

// copies a frame newer than `after`; returns its length, or 0 after `timeout_ms`
static size_t waitFrame(uint32_t after, uint8_t** out, size_t* cap, uint32_t* seq, uint32_t timeout_ms) {
  uint32_t t0 = millis();
  while (frameSeq == after) {
    if (millis() - t0 > timeout_ms) return 0;
    vTaskDelay(pdMS_TO_TICKS(20));
  }
  if (xSemaphoreTake(frameMux, pdMS_TO_TICKS(200)) != pdTRUE) return 0;
  size_t len = frameLen;
  if (len > *cap) {
    uint8_t* nb = (uint8_t*)ps_realloc(*out, len);
    if (!nb) { xSemaphoreGive(frameMux); return 0; }
    *out = nb;
    *cap = len;
  }
  memcpy(*out, frameBuf, len);
  *seq = frameSeq;
  xSemaphoreGive(frameMux);
  return len;
}

static esp_err_t sendJson(httpd_req_t* req, JsonDocument& doc) {
  String body;
  serializeJson(doc, body);
  httpd_resp_set_type(req, "application/json");
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  return httpd_resp_send(req, body.c_str(), body.length());
}

static esp_err_t statusHandler(httpd_req_t* req) {
  JsonDocument doc;
  doc["uptime_s"] = millis() / 1000;
  doc["rssi"] = WiFi.RSSI();
  doc["ip"] = WiFi.localIP().toString();
  doc["free_heap"] = ESP.getFreeHeap();
  doc["free_psram"] = ESP.getFreePsram();
  doc["time"] = nowEpoch();
  doc["fps"] = g_stats.fps;
  doc["analyze_ms"] = g_stats.analyze_ms;
  doc["frames"] = g_stats.frames;
  doc["triggers"] = g_stats.triggers;
  doc["photos"] = g_stats.photos;
  doc["night"] = g_stats.night;
  doc["sensor"] = cameraSensorName();
  doc["switch_up_ms"] = g_stats.switch_up_ms;
  doc["switch_down_ms"] = g_stats.switch_down_ms;
  JsonObject m = doc["motion"].to<JsonObject>();
  m["changed_blocks"] = g_stats.last.changed_blocks;
  m["roi_blocks"] = g_stats.last.roi_blocks;
  m["brightness"] = g_stats.last.brightness;
  m["global_change"] = g_stats.last.global_change;
  m["warming_up"] = g_stats.last.warming_up;
  UploadStats u = uploaderStats();
  JsonObject up = doc["upload"].to<JsonObject>();
  up["sent"] = u.sent;
  up["failed"] = u.failed;
  up["dropped"] = u.dropped;
  up["queued"] = u.queued;
  up["last_http"] = u.last_http;
  return sendJson(req, doc);
}

static volatile bool cameraDirty = false;
bool webuiTakeCameraDirty() {
  bool d = cameraDirty;
  cameraDirty = false;
  return d;
}

static esp_err_t configGetHandler(httpd_req_t* req) {
  JsonDocument doc;
  settingsToJson(doc.to<JsonObject>());
  return sendJson(req, doc);
}

static esp_err_t configPostHandler(httpd_req_t* req) {
  if (req->content_len > 2048) return httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "too large");
  // heap buffer: the httpd task stack is small (an overflow used to reboot the camera on save)
  std::unique_ptr<char[]> buf(new (std::nothrow) char[req->content_len + 1]);
  if (!buf) return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "out of memory");
  int got = 0;
  while (got < (int)req->content_len) {
    int r = httpd_req_recv(req, buf.get() + got, req->content_len - got);
    if (r <= 0) return httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "recv");
    got += r;
  }
  buf[got] = 0;
  JsonDocument in;
  if (deserializeJson(in, buf.get())) return httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "json");
  // sensor changes must run in the main loop (it owns the camera)
  if (settingsFromJson(in.as<JsonObjectConst>())) cameraDirty = true;
  JsonDocument doc;
  settingsToJson(doc.to<JsonObject>());
  return sendJson(req, doc);
}

// detection diagnostics: PGM with the analysis image (left half) and the background (right)
static esp_err_t motionPgmHandler(httpd_req_t* req) {
  const size_t cap = 2 * 200 * 150;
  std::unique_ptr<uint8_t[]> img(new (std::nothrow) uint8_t[cap]);
  if (!img) return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "out of memory");
  int w = 0, h = 0;
  const size_t n = motionDebugImage(img.get(), cap, &w, &h);
  if (!n) return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "no data");
  char hdr[32];
  const int hl = snprintf(hdr, sizeof(hdr), "P5\n%d %d\n255\n", w, h);
  httpd_resp_set_type(req, "image/x-portable-graymap");
  httpd_resp_send_chunk(req, hdr, hl);
  httpd_resp_send_chunk(req, (const char*)img.get(), n);
  return httpd_resp_send_chunk(req, nullptr, 0);
}

static esp_err_t captureHandler(httpd_req_t* req) {
  captureWantedUntil = millis() + 3000;
  uint8_t* buf = nullptr;
  size_t cap = 0;
  uint32_t seq;
  size_t len = waitFrame(frameSeq, &buf, &cap, &seq, 2500);
  if (!len) {
    free(buf);
    return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "no frame");
  }
  httpd_resp_set_type(req, "image/jpeg");
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  esp_err_t r = httpd_resp_send(req, (const char*)buf, len);
  free(buf);
  return r;
}

#define BOUNDARY "birdcamframe"
static esp_err_t streamHandler(httpd_req_t* req) {
  httpd_resp_set_type(req, "multipart/x-mixed-replace;boundary=" BOUNDARY);
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  streamClients++;
  uint8_t* buf = nullptr;
  size_t cap = 0;
  uint32_t seq = 0;
  esp_err_t r = ESP_OK;
  char part[96];
  while (r == ESP_OK) {
    size_t len = waitFrame(seq, &buf, &cap, &seq, 5000);
    if (!len) continue;
    int hl = snprintf(part, sizeof(part), "\r\n--" BOUNDARY "\r\nContent-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n", len);
    r = httpd_resp_send_chunk(req, part, hl);
    if (r == ESP_OK) r = httpd_resp_send_chunk(req, (const char*)buf, len);
  }
  streamClients--;
  free(buf);
  return r;
}

static esp_err_t rootHandler(httpd_req_t* req) {
  static const char page[] =
      "<!doctype html><meta charset=utf-8><title>birdcam</title>"
      "<style>body{font-family:sans-serif;margin:1rem}img{max-width:100%}</style>"
      "<h1>birdcam</h1><p><a href=/status>/status</a> &middot; <a href=/config>/config</a> &middot; "
      "<a href=/capture>/capture</a></p><img id=s>"
      "<script>s.src=location.protocol+'//'+location.hostname+':81/stream'</script>";
  httpd_resp_set_type(req, "text/html");
  return httpd_resp_send(req, page, sizeof(page) - 1);
}

void webuiBegin() {
  frameMux = xSemaphoreCreateMutex();

  httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
  cfg.server_port = 80;
  cfg.ctrl_port = 32768;
  cfg.max_uri_handlers = 8;
  cfg.stack_size = 8192;  // JSON and NVS writes in handlers
  httpd_handle_t main = nullptr;
  if (httpd_start(&main, &cfg) == ESP_OK) {
    httpd_uri_t uris[] = {
        {"/", HTTP_GET, rootHandler, nullptr},
        {"/status", HTTP_GET, statusHandler, nullptr},
        {"/config", HTTP_GET, configGetHandler, nullptr},
        {"/config", HTTP_POST, configPostHandler, nullptr},
        {"/capture", HTTP_GET, captureHandler, nullptr},
        {"/motion.pgm", HTTP_GET, motionPgmHandler, nullptr},
    };
    for (auto& u : uris) httpd_register_uri_handler(main, &u);
  }

  httpd_config_t scfg = HTTPD_DEFAULT_CONFIG();
  scfg.server_port = 81;
  scfg.ctrl_port = 32769;
  httpd_handle_t stream = nullptr;
  if (httpd_start(&stream, &scfg) == ESP_OK) {
    httpd_uri_t u = {"/stream", HTTP_GET, streamHandler, nullptr};
    httpd_register_uri_handler(stream, &u);
  }
}
