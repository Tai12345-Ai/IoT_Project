// Cấu hình mặc định. Giá trị riêng đặt trong include/secrets*.h (không commit).
#pragma once

#ifdef REAL_NODE

#if __has_include("secrets_node.h")
#include "secrets_node.h"  // WIFI_SSID, WIFI_PASSWORD, MQTT_HOST, MQTT_PASSWORD_Z1, MQTT_PASSWORD_Z2, MQTT_CA
#else
#error "Thiếu include/secrets_node.h: chạy python scripts/node.py"
#endif
#define TOPIC_PREFIX ""
#define WIFI_CHANNEL 0  // 0: tự dò kênh
#define MQTT_PORT 8883
#define MQTT_USER NODE_ID
#define SIMULATED false
#if ZONE == 2
#define NODE_ID "node-z2"
#define MQTT_PASSWORD MQTT_PASSWORD_Z2
#define FW_VERSION "z2-0.1"
#else
#define NODE_ID "node-z1"
#define MQTT_PASSWORD MQTT_PASSWORD_Z1
#define FW_VERSION "z1-0.1"
#endif
#define STATUS_ON LOW  // LED xanh trên SuperMini sáng ở mức thấp
#define CO2_WARMUP_MS 60000
#define MQTT_TIMEOUT_MS 8000  // Wi-Fi mất gói: TCP cần vài giây để gửi lại

#else  // Wokwi

#if __has_include("secrets.h")
#include "secrets.h"
#endif

#ifndef TOPIC_PREFIX
#error "Thiếu include/secrets.h: chạy python scripts/wokwi.py build"
#endif

#ifndef WIFI_SSID
#define WIFI_SSID "Wokwi-GUEST"
#define WIFI_PASSWORD ""
#define WIFI_CHANNEL 6
#endif

#ifndef MQTT_HOST
#define MQTT_HOST "broker.hivemq.com"  // broker công cộng: chỉ dùng cho dữ liệu mô phỏng
#define MQTT_PORT 1883
#endif

#define NODE_ID "node-z1"
#define MQTT_USER nullptr
#define MQTT_PASSWORD nullptr
#define FW_VERSION "wokwi-0.1"
#define SIMULATED true
#define STATUS_ON HIGH
#define CO2_WARMUP_MS 0
#define MQTT_TIMEOUT_MS 3000

#endif

#define ROOM_ID "R101"

// Chân GPIO, theo docs/hardware/mua-linh-kien.md
#define PIN_DHT 6          // Wokwi: DHT22 thay AHT20
#define PIN_LDR 1          // Bo thật Z2: AO của module quang trở. Wokwi: thay BH1750
#define PIN_CO2_POT 3      // Wokwi: biến trở thay MH-Z19
#define PIN_SDA 6          // Bo thật Z1: BH1750
#define PIN_SCL 7
#define PIN_CO2_RX 4       // Bo thật Z1: nối chân TX của cảm biến CO2
#define PIN_PIR 10
#define PIN_LIGHT 5
#define PIN_FAN 0          // Z2 và Wokwi: LED thay quạt
#define PIN_BUTTON 9
#define PIN_STATUS 8
