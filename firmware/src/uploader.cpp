// Photo upload queue: JPEG copies in PSRAM, a separate task on core 0, retries.
#include <HTTPClient.h>
#include <WiFi.h>
#include "app.h"
#include "config.h"
#include "secrets.h"

struct Job {
  uint8_t* buf;
  size_t len;
  char event_id[20];
  uint8_t seq;
  float score;
  double ts;
};

static const int QUEUE_LEN = 10;
static QueueHandle_t queue;
static UploadStats stats;
static portMUX_TYPE statsMux = portMUX_INITIALIZER_UNLOCKED;

static void freeJob(Job* j) {
  if (!j) return;
  free(j->buf);
  free(j);
}

// 0 = sent, >0 HTTP code, <0 network error
static int postJob(const Job* j) {
  HTTPClient http;
  http.setTimeout(10000);
  if (!http.begin(SERVER_URL)) return -100;
  http.addHeader("Content-Type", "image/jpeg");
  http.addHeader("X-Device-Token", DEVICE_TOKEN);
  http.addHeader("X-Event-Id", j->event_id);
  http.addHeader("X-Seq", String(j->seq));
  http.addHeader("X-Motion-Score", String(j->score, 1));
  if (j->ts > 1.6e9) http.addHeader("X-Capture-Time", String(j->ts, 3));
  int code = http.POST(j->buf, j->len);
  http.end();
  return code;
}

static void uploaderTask(void*) {
  for (;;) {
    Job* j = nullptr;
    if (xQueueReceive(queue, &j, portMAX_DELAY) != pdTRUE) continue;
    int code = 0;
    for (int attempt = 0; attempt < 5; attempt++) {
      if (WiFi.status() != WL_CONNECTED) {
        vTaskDelay(pdMS_TO_TICKS(2000));
        continue;
      }
      code = postJob(j);
      // 2xx = OK; 4xx = our mistake (token, format): retrying will not help
      if ((code >= 200 && code < 300) || (code >= 400 && code < 500)) break;
      vTaskDelay(pdMS_TO_TICKS(1000 << attempt));  // 1, 2, 4, 8 s
    }
    portENTER_CRITICAL(&statsMux);
    stats.last_http = code;
    if (code >= 200 && code < 300) stats.sent++; else stats.failed++;
    portEXIT_CRITICAL(&statsMux);
    if (!(code >= 200 && code < 300)) Serial.printf("[up] upload failed (%d)\n", code);
    freeJob(j);
  }
}

bool uploaderBegin() {
  queue = xQueueCreate(QUEUE_LEN, sizeof(Job*));
  if (!queue) return false;
  return xTaskCreatePinnedToCore(uploaderTask, "uploader", 8192, nullptr, 1, nullptr, 0) == pdPASS;
}

bool uploaderEnqueue(const uint8_t* jpg, size_t len, const char* event_id, uint8_t seq, float score, double ts) {
  Job* j = (Job*)malloc(sizeof(Job));
  if (!j) return false;
  j->buf = (uint8_t*)ps_malloc(len);
  if (!j->buf) { free(j); return false; }
  memcpy(j->buf, jpg, len);
  j->len = len;
  strlcpy(j->event_id, event_id, sizeof(j->event_id));
  j->seq = seq;
  j->score = score;
  j->ts = ts;

  bool dropped = false;
  if (xQueueSend(queue, &j, 0) != pdTRUE) {
    Job* old = nullptr;
    if (xQueueReceive(queue, &old, 0) == pdTRUE) { freeJob(old); dropped = true; }
    if (xQueueSend(queue, &j, 0) != pdTRUE) { freeJob(j); dropped = true; }
  }
  if (dropped) {
    portENTER_CRITICAL(&statsMux);
    stats.dropped++;
    portEXIT_CRITICAL(&statsMux);
  }
  return !dropped;
}

UploadStats uploaderStats() {
  portENTER_CRITICAL(&statsMux);
  UploadStats s = stats;
  portEXIT_CRITICAL(&statsMux);
  s.queued = uxQueueMessagesWaiting(queue);
  return s;
}
