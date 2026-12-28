// Node ClassTwin: cùng hợp đồng dữ liệu MQTT v1 với simulator/node.py.
#include <Arduino.h>
#include <ArduinoJson.h>
#include <MQTT.h>
#include <WiFi.h>
#ifdef REAL_NODE
#include <WiFiClientSecure.h>
#endif
#include <esp_sntp.h>
#include <sys/time.h>

#include <deque>
#include <string>

#include "config.h"
#include "sensors.h"

static const size_t BUFFER_SIZE = 360;
static const uint32_t FALLBACK_AFTER_MS = 60000;
static const uint32_t RECONNECT_EVERY_MS = 5000;
static const uint32_t WIFI_RETRY_MS = 15000;
static const uint32_t CLOCK_RETRY_MS = 20000;
static const uint32_t PRESENCE_EVENT_GAP_MS = 5000;

struct Sample {
  int64_t ts;  // 0: chưa đồng bộ giờ
  uint32_t seq;
  Readings r;
  bool presence;
};

struct Policy {
  bool valid = false;
  int light_pct = 0;
  float fan_on_c = NAN;
  float fan_on_co2 = NAN;
};

struct Incoming {
  std::string topic, payload;
};

#ifdef REAL_NODE
// Nối theo IP nhưng kiểm tra chứng chỉ theo tên "mosquitto" (có sẵn trong SAN của broker),
// nên đổi mạng không phải tạo lại chứng chỉ.
class BrokerClient : public WiFiClientSecure {
 public:
  using WiFiClientSecure::connect;
  int connect(const char* host, uint16_t port) override {
    IPAddress ip;
    return WiFi.hostByName(host, ip) ? connect(ip, port, "mosquitto", MQTT_CA, nullptr, nullptr) : 0;
  }
};
static BrokerClient net;
#else
static WiFiClient net;
#endif
static MQTTClient mqtt(1024);
static std::deque<Sample> backlog;
static std::deque<Incoming> inbox;

static char bootId[9];
static uint32_t seqNo = 0;
static int lightPct = 0;
static int fanOn = 0;
static uint32_t telemetryMs = 10000;
static uint32_t holdMs = 300000;
static Policy policy;
static Readings latest = {NAN, NAN, NAN, NAN, NAN};

static bool hadMotion = false;
static bool motionSinceSample = false;
static uint32_t lastMotionMs = 0;
static uint32_t offlineSinceMs = 0;
static bool forcedOffline = false;
static bool demandTemp = false;
static bool demandCo2 = false;

static String topicOf(const char* kind) {
  return String(TOPIC_PREFIX) + "classtwin/v1/" ROOM_ID "/" NODE_ID "/" + kind;
}

static int64_t nowMs() {
  timeval tv;
  gettimeofday(&tv, nullptr);
  if (tv.tv_sec < 1700000000) return 0;  // chưa đồng bộ NTP
  return static_cast<int64_t>(tv.tv_sec) * 1000 + tv.tv_usec / 1000;
}

static const char* resetReason() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON: return "poweron";
    case ESP_RST_SW: return "software";
    case ESP_RST_PANIC: return "panic";
    case ESP_RST_BROWNOUT: return "brownout";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT: return "watchdog";
    default: return "other";
  }
}

static bool publishJson(const char* kind, JsonDocument& doc, bool retained = false) {
  if (!mqtt.connected()) return false;
  doc["v"] = 1;
  doc["node"] = NODE_ID;
  String body;
  serializeJson(doc, body);
  bool ok = mqtt.publish(topicOf(kind), body, retained, 1);
  Serial.printf("-> %s %s%s\n", kind, body.c_str(), ok ? "" : "  [loi gui]");
  return ok;
}

static void publishState() {
  JsonDocument doc;
  doc["boot_id"] = bootId;
  doc["uptime_s"] = millis() / 1000;
  doc["reset_reason"] = resetReason();
  doc["fw"] = FW_VERSION;
  doc["light"] = lightPct;
  doc["fan"] = fanOn;
  publishJson("state", doc, true);
}

static void setActuators(int light, int fan) {
  if (light == lightPct && fan == fanOn) return;
  lightPct = light;
  fanOn = fan;
  analogWrite(PIN_LIGHT, lightPct * 255 / 100);
  digitalWrite(PIN_FAN, fanOn);
  Serial.printf("den %d %%, quat %s\n", lightPct, fanOn ? "BAT" : "TAT");
}

static bool sendSample(const Sample& s, bool buffered) {
  JsonDocument doc;
  doc["boot_id"] = bootId;
  doc["seq"] = s.seq;
  if (s.ts) doc["ts"] = s.ts;
  else doc["ts"] = nullptr;
  if (!isnan(s.r.temp_c)) doc["temp_c"] = serialized(String(s.r.temp_c, 2));
  if (!isnan(s.r.rh)) doc["rh"] = serialized(String(s.r.rh, 2));
  if (!isnan(s.r.co2_ppm)) doc["co2_ppm"] = serialized(String(s.r.co2_ppm, 0));
  if (!isnan(s.r.lux)) doc["lux"] = serialized(String(s.r.lux, 1));
  if (!isnan(s.r.light_pct)) doc["light_pct"] = serialized(String(s.r.light_pct, 1));
  doc["presence"] = s.presence;
  doc["buffered"] = buffered;
  doc["sim"] = SIMULATED;
  if (millis() < CO2_WARMUP_MS) doc["warmup"] = true;
  return publishJson("telemetry", doc);
}

static void takeSample() {
  latest = sensorsRead(lightPct);
  Sample s{nowMs(), ++seqNo, latest, motionSinceSample || digitalRead(PIN_PIR) == HIGH};
  motionSinceSample = false;
  if (sendSample(s, false)) {
    publishState();
    return;
  }
  if (!s.ts) return;  // server loại mẫu đệm không có timestamp
  if (backlog.size() >= BUFFER_SIZE) backlog.pop_front();
  backlog.push_back(s);
  Serial.printf("mat ket noi, dem mau (%u)\n", static_cast<unsigned>(backlog.size()));
}

static void applyConfig(JsonDocument& doc) {
  telemetryMs = max(1, doc["telemetry_s"] | 10) * 1000UL;
  holdMs = max(1, doc["t_hold_s"] | 300) * 1000UL;
  JsonObject p = doc["policy"];
  policy.valid = !p.isNull();
  if (policy.valid) {
    policy.light_pct = constrain(p["light_pct"] | 0, 0, 100);
    policy.fan_on_c = p["fan_on_c"] | NAN;
    policy.fan_on_co2 = p["fan_on_co2"] | NAN;
  }
  Serial.printf("nhan cau hinh, mode %s\n", doc["mode"] | "?");
}

static void applyCommand(JsonDocument& doc) {
  const char* cmdId = doc["cmd_id"] | "";
  const char* actuator = doc["actuator"] | "";
  int64_t expiresAt = doc["expires_at"] | static_cast<int64_t>(0);
  int64_t now = nowMs();
  int value = doc["value"] | -1;
  JsonDocument ack;
  ack["cmd_id"] = cmdId;
  if (now && expiresAt < now) {
    ack["result"] = "expired";
  } else if (doc["value"].is<int>() && !strcmp(actuator, "light") && value >= 0 && value <= 100) {
    setActuators(value, fanOn);
    ack["result"] = "ok";
    ack["light"] = lightPct;
  } else if (doc["value"].is<int>() && !strcmp(actuator, "fan") && (value == 0 || value == 1)) {
    setActuators(lightPct, value);
    ack["result"] = "ok";
    ack["fan"] = fanOn;
  } else {
    ack["result"] = "rejected";
  }
  publishJson("cmd/ack", ack);
  publishState();
}

// Không publish bên trong callback của thư viện MQTT: chỉ xếp hàng.
static void onMessage(MQTTClient*, char topic[], char bytes[], int length) {
  if (inbox.size() < 8) inbox.push_back({topic, std::string(bytes ? bytes : "", length)});
}

static void handleInbox() {
  while (!inbox.empty()) {
    Incoming m = inbox.front();
    inbox.pop_front();
    JsonDocument doc;
    if (deserializeJson(doc, m.payload.c_str(), m.payload.size()) || (doc["v"] | 0) != 1) continue;
    if (String(m.topic.c_str()) == topicOf("config")) applyConfig(doc);
    else applyCommand(doc);
  }
}

// Thư viện Wi-Fi không tự thử lại với một số mã lỗi (ví dụ 39: hết giờ chờ).
static void keepWifi() {
  static uint32_t lastOk = 0, lastClock = 0;
  if (WiFi.status() == WL_CONNECTED) {
    lastOk = millis();
    // Hỏi giờ sau khi có mạng: hỏi trước đó sẽ lỗi và SNTP giãn dần thời gian thử lại.
    if (!nowMs() && (!lastClock || millis() - lastClock >= CLOCK_RETRY_MS)) {
      lastClock = millis();
      configTime(0, 0, "time.google.com", "time.cloudflare.com", "pool.ntp.org");
    }
  } else if (millis() - lastOk >= WIFI_RETRY_MS) {
    lastOk = millis();
    WiFi.disconnect();
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD, WIFI_CHANNEL);
  }
}

static void connectIfNeeded() {
  static uint32_t lastTry = 0;
  if (forcedOffline || mqtt.connected() || WiFi.status() != WL_CONNECTED) return;
  if (lastTry && millis() - lastTry < RECONNECT_EVERY_MS) return;
  lastTry = millis();
  net.stop();
  String will = "{\"v\":1,\"node\":\"" NODE_ID "\",\"status\":\"offline\"}";
  mqtt.setWill(topicOf("status").c_str(), will.c_str(), true, 1);
  String clientId = String("ct-" NODE_ID "-") + bootId;
  if (!mqtt.connect(clientId.c_str(), MQTT_USER, MQTT_PASSWORD)) {
    Serial.printf("chua noi duoc %s (loi %d)\n", MQTT_HOST, static_cast<int>(mqtt.lastError()));
    return;
  }
  Serial.println("da noi MQTT");
  mqtt.subscribe(topicOf("cmd"), 1);
  mqtt.subscribe(topicOf("config"), 1);
  JsonDocument status;
  status["status"] = "online";
  publishJson("status", status, true);
  publishState();
}

// Mất kết nối quá 60 s: tự điều khiển theo chính sách đã nhận (REL-03).
static void localFallback() {
  if (!policy.valid || !offlineSinceMs || millis() - offlineSinceMs < FALLBACK_AFTER_MS) return;
  if (!hadMotion || millis() - lastMotionMs >= holdMs) {
    setActuators(0, 0);
    return;
  }
  if (!isnan(policy.fan_on_c) && !isnan(latest.temp_c)) {
    if (latest.temp_c >= policy.fan_on_c) demandTemp = true;
    else if (latest.temp_c <= policy.fan_on_c - 1.0f) demandTemp = false;
  } else if (isnan(policy.fan_on_c)) {
    demandTemp = false;
  }
  if (!isnan(policy.fan_on_co2) && !isnan(latest.co2_ppm)) {
    if (latest.co2_ppm >= policy.fan_on_co2) demandCo2 = true;
    else if (latest.co2_ppm <= policy.fan_on_co2 - 100.0f) demandCo2 = false;
  } else if (isnan(policy.fan_on_co2)) {
    demandCo2 = false;
  }
  setActuators(policy.light_pct, demandTemp || demandCo2);
}

static void readPir() {
  static bool wasHigh = false;
  static uint32_t lastEvent = 0;
  bool high = digitalRead(PIN_PIR) == HIGH;
  if (high) {
    hadMotion = true;
    motionSinceSample = true;
    lastMotionMs = millis();
  }
  if (high && !wasHigh && (!lastEvent || millis() - lastEvent >= PRESENCE_EVENT_GAP_MS)) {
    lastEvent = millis();
    JsonDocument doc;
    doc["type"] = "presence";
    if (nowMs()) doc["ts"] = nowMs();
    publishJson("event", doc);
  }
  wasHigh = high;
}

static void readButton() {
  static bool stable = HIGH, raw = HIGH;
  static uint32_t changedAt = 0;
  bool now = digitalRead(PIN_BUTTON);
  if (now != raw) {
    raw = now;
    changedAt = millis();
  }
  if (raw == stable || millis() - changedAt < 30) return;
  stable = raw;
  if (stable != LOW) return;
  JsonDocument doc;
  doc["type"] = "button";
  if (nowMs()) doc["ts"] = nowMs();
  if (!publishJson("event", doc)) setActuators(lightPct > 0 ? 0 : 100, fanOn);  // offline: tự đảo đèn
}

// Gõ x trong Serial Monitor để giả lập mất mạng / có mạng lại.
static void readSerial() {
  while (Serial.available()) {
    if (Serial.read() != 'x') continue;
    forcedOffline = !forcedOffline;
    if (forcedOffline) net.stop();
    Serial.println(forcedOffline ? "=== NGAT MANG (gia lap) ===" : "=== CO MANG LAI ===");
  }
}

void setup() {
  Serial.begin(115200);
  snprintf(bootId, sizeof(bootId), "%08x", static_cast<unsigned>(esp_random()));
  pinMode(PIN_PIR, INPUT);
  pinMode(PIN_BUTTON, INPUT_PULLUP);
  pinMode(PIN_FAN, OUTPUT);
  pinMode(PIN_STATUS, OUTPUT);
  analogWrite(PIN_LIGHT, 0);
  sensorsBegin();

  WiFi.onEvent([](WiFiEvent_t, WiFiEventInfo_t info) {
    Serial.printf("mat Wi-Fi, ma loi %d\n", info.wifi_sta_disconnected.reason);
  }, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  WiFi.onEvent([](WiFiEvent_t, WiFiEventInfo_t) {
    Serial.printf("da vao Wi-Fi, IP %s, song %d dBm\n", WiFi.localIP().toString().c_str(), WiFi.RSSI());
  }, ARDUINO_EVENT_WIFI_STA_GOT_IP);
  WiFi.mode(WIFI_STA);
#ifdef REAL_NODE
  // Bo SuperMini phát ở mức tối đa bị router từ chối (mã 2, 0/5 lần vào được); ở 8,5 dBm vào được 5/5.
  WiFi.setTxPower(WIFI_POWER_8_5dBm);
#endif
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD, WIFI_CHANNEL);
  sntp_set_sync_interval(60000);  // đồng hồ mô phỏng có thể trôi, đồng bộ lại thường xuyên
#ifdef REAL_NODE
  WiFi.setSleep(false);  // chạy bằng nguồn USB: ưu tiên kết nối ổn định hơn tiết kiệm điện
#endif

#ifdef REAL_NODE
  net.setTimeout(5);           // giây; mặc định 30 s sẽ chặn vòng lặp khi broker tắt
  net.setHandshakeTimeout(8);
#endif
  mqtt.begin(MQTT_HOST, MQTT_PORT, net);
  mqtt.setOptions(15, true, MQTT_TIMEOUT_MS);
  mqtt.onMessageAdvanced(onMessage);
  Serial.printf("ClassTwin %s, boot %s, prefix %s\n", NODE_ID, bootId, TOPIC_PREFIX);
}

void loop() {
  static uint32_t lastSample = 0;
  readSerial();
  sensorsPoll();
  keepWifi();
  connectIfNeeded();
  if (!forcedOffline) mqtt.loop();
  handleInbox();
  readPir();
  readButton();

  bool online = !forcedOffline && mqtt.connected();
  if (online) offlineSinceMs = 0;
  else if (!offlineSinceMs) offlineSinceMs = millis() | 1;
  digitalWrite(PIN_STATUS, online ? STATUS_ON : (millis() / 300) % 2);

  if (online && !backlog.empty() && sendSample(backlog.front(), true)) backlog.pop_front();
  if (!lastSample || millis() - lastSample >= telemetryMs) {
    lastSample = millis() | 1;
    takeSample();
  }
  localFallback();
  delay(10);
}
