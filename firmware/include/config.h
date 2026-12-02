// Cấu hình mặc định. Giá trị riêng đặt trong include/secrets.h (không commit).
#pragma once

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

#define ROOM_ID "R101"
#define NODE_ID "node-z1"
#define FW_VERSION "wokwi-0.1"

// Chân GPIO, theo docs/hardware/mua-linh-kien.md
#define PIN_DHT 6          // Wokwi: DHT22 thay AHT20
#define PIN_LDR 1          // Wokwi: quang trở thay BH1750
#define PIN_CO2_POT 3      // Wokwi: biến trở thay MH-Z19
#define PIN_PIR 10
#define PIN_LIGHT 5
#define PIN_FAN 0          // Wokwi: LED thay quạt
#define PIN_BUTTON 9
#define PIN_STATUS 8
